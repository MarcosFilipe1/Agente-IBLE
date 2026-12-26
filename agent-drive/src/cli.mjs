import { archiveFile, downloadFile, listFolder } from "./drive.mjs";

const [command, ...args] = process.argv.slice(2);

try {
  if (command === "list") {
    const files = await listFolder();
    console.log(JSON.stringify(files, null, 2));
  } else if (command === "find") {
    const query = args.join(" ").trim();
    if (!query) throw new Error("Usage: node src/cli.mjs find <name fragment>");
    const files = await listFolder({ query });
    console.log(JSON.stringify(files, null, 2));
  } else if (command === "download") {
    const [fileId, outputDirectory] = args;
    if (!fileId) throw new Error("Usage: node src/cli.mjs download <file-id> [output-directory]");
    const file = await downloadFile(fileId, outputDirectory);
    console.log(`Downloaded ${file.name} to ${file.localPath}`);
  } else if (command === "archive") {
    const [fileId] = args;
    if (!fileId) throw new Error("Usage: node src/cli.mjs archive <file-id>");
    const file = await archiveFile(fileId);
    console.log(file.alreadyArchived ? `${file.name} is already in JÁ USADAS.` : `Moved ${file.name} to JÁ USADAS.`);
  } else {
    throw new Error("Commands: list, find <name fragment>, download <file-id> [output-directory], archive <file-id>");
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
