import { createWriteStream, readFileSync } from "node:fs";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { pipeline } from "node:stream/promises";
import { google } from "googleapis";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function loadEnv() {
  const envPath = path.join(ROOT, ".env");
  try {
    const content = readFileSync(envPath, "utf8");
    for (const raw of content.split(/\r?\n/)) {
      const line = raw.trim();
      if (!line || line.startsWith("#") || !line.includes("=")) continue;
      const index = line.indexOf("=");
      const key = line.slice(0, index).trim();
      const value = line.slice(index + 1).trim();
      if (key && !(key in process.env)) process.env[key] = value;
    }
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
}

loadEnv();

function required(name) {
  const value = process.env[name]?.trim();
  if (!value) throw new Error(`Missing ${name}; configure agent-drive/.env first.`);
  return value;
}

export function getDrive() {
  const auth = new google.auth.OAuth2(
    required("GOOGLE_CLIENT_ID"),
    required("GOOGLE_CLIENT_SECRET"),
    process.env.GOOGLE_REDIRECT_URI || "http://127.0.0.1",
  );
  auth.setCredentials({ refresh_token: required("GOOGLE_REFRESH_TOKEN") });
  return google.drive({ version: "v3", auth });
}

export function getFolderId() {
  return required("DRIVE_FOLDER_ID");
}

const FILE_FIELDS = "id,name,mimeType,size,modifiedTime,webViewLink,parents";

export async function listFolder({ query = "", pageSize = 100 } = {}) {
  const drive = getDrive();
  const folderId = getFolderId();
  const escapedFolderId = folderId.replaceAll("'", "\\'");
  const clauses = [`'${escapedFolderId}' in parents`, "trashed = false"];
  if (query.trim()) {
    const escapedQuery = query.replaceAll("'", "\\'");
    clauses.push(`name contains '${escapedQuery}'`);
  }

  const files = [];
  let pageToken;
  do {
    const response = await drive.files.list({
      q: clauses.join(" and "),
      pageSize,
      pageToken,
      orderBy: "name",
      fields: `nextPageToken,files(${FILE_FIELDS})`,
      supportsAllDrives: true,
      includeItemsFromAllDrives: true,
    });
    files.push(...(response.data.files ?? []));
    pageToken = response.data.nextPageToken;
  } while (pageToken);

  return files;
}

export async function downloadFile(fileId, outputDirectory = path.join(ROOT, "downloads")) {
  if (!/^[\w-]+$/.test(fileId)) throw new Error("Invalid Drive file ID.");
  const drive = getDrive();
  const metadata = await drive.files.get({
    fileId,
    fields: FILE_FIELDS,
    supportsAllDrives: true,
  });
  const name = path.basename(metadata.data.name || fileId).replace(/[<>:"/\\|?*\x00-\x1f]/g, "_");
  await mkdir(outputDirectory, { recursive: true });
  const destination = path.resolve(outputDirectory, name);
  const media = await drive.files.get(
    { fileId, alt: "media", supportsAllDrives: true },
    { responseType: "stream" },
  );
  await pipeline(media.data, createWriteStream(destination, { flags: "wx" }));
  return { ...metadata.data, localPath: destination };
}

export async function archiveFile(fileId) {
  if (!/^[\w-]+$/.test(fileId)) throw new Error("Invalid Drive file ID.");
  const targetFolderId = required("DRIVE_USED_FOLDER_ID");
  const drive = getDrive();
  const current = await drive.files.get({
    fileId,
    fields: `${FILE_FIELDS},capabilities(canEdit,canMoveItemWithinDrive)`,
    supportsAllDrives: true,
  });
  const parents = current.data.parents ?? [];
  if (parents.includes(targetFolderId)) {
    return { ...current.data, archived: false, alreadyArchived: true };
  }
  if (current.data.capabilities?.canMoveItemWithinDrive === false) {
    throw new Error(`Drive does not allow moving ${current.data.name} within the current shared folder.`);
  }

  const moved = await drive.files.update({
    fileId,
    addParents: targetFolderId,
    removeParents: parents.join(","),
    fields: FILE_FIELDS,
    supportsAllDrives: true,
  });
  return { ...moved.data, archived: true, alreadyArchived: false };
}
