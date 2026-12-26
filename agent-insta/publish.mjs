// Publica no Instagram pela API oficial da Meta. Node 18+, sem dependências.
// Uso: node publish.mjs image|reel|story --url URL [--caption "..."]
//      node publish.mjs carousel --urls URL1 URL2 [...] [--caption "..."]
import { readFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const envPath = join(dirname(fileURLToPath(import.meta.url)), ".env");
if (existsSync(envPath)) {
  for (const line of readFileSync(envPath, "utf8").split("\n")) {
    const m = line.match(/^\s*([\w.]+)\s*=\s*(.*)\s*$/);
    if (m && !(m[1] in process.env)) process.env[m[1]] = m[2];
  }
}

const HOST = process.env.GRAPH_HOST || "graph.instagram.com";
const VERSION = process.env.GRAPH_VERSION || "v25.0";
const TOKEN = process.env.INSTAGRAM_ACCESS_TOKEN || "";
const IG_ID = process.env.INSTAGRAM_USER_ID || "";
if (!TOKEN || !IG_ID) {
  console.error("Falta preencher INSTAGRAM_ACCESS_TOKEN e INSTAGRAM_USER_ID no .env");
  process.exit(1);
}

async function api(method, path, params) {
  const body = new URLSearchParams({ ...params, access_token: TOKEN });
  const url = `https://${HOST}/${VERSION}/${path}` +
    (method === "GET" ? `?${body}` : "");
  const res = await fetch(url, method === "GET" ? {} : { method, body });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(`Erro da Meta (${res.status}) em ${method} /${path}: ${JSON.stringify(data)}`);
  return data;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFinished(containerId, timeoutMs = 300_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const s = await api("GET", containerId, { fields: "status_code,status" });
    if (s.status_code === "FINISHED") return;
    if (["ERROR", "EXPIRED"].includes(s.status_code))
      throw new Error(`Contêiner ${containerId} falhou: ${JSON.stringify(s)}`);
    await sleep(5000);
  }
  throw new Error(`Timeout esperando o contêiner ${containerId} ficar FINISHED.`);
}

const createContainer = async (params) => (await api("POST", `${IG_ID}/media`, params)).id;

async function publishContainer(containerId) {
  await waitFinished(containerId);
  return (await api("POST", `${IG_ID}/media_publish`, { creation_id: containerId })).id;
}

const isVideo = (url) => /\.(mp4|mov)$/i.test(new URL(url).pathname);

async function publish(kind, { url, urls, caption = "" }) {
  if (kind === "image")
    return publishContainer(await createContainer({ image_url: url, caption }));
  if (kind === "reel")
    return publishContainer(await createContainer({ media_type: "REELS", video_url: url, caption }));
  if (kind === "story")
    return publishContainer(await createContainer({
      media_type: "STORIES", [isVideo(url) ? "video_url" : "image_url"]: url }));
  if (kind === "carousel") {
    if (!urls || urls.length < 2 || urls.length > 10)
      throw new Error("Carrossel precisa de 2 a 10 itens.");
    const children = [];
    for (const u of urls) {
      const child = await createContainer(isVideo(u)
        ? { is_carousel_item: "true", media_type: "VIDEO", video_url: u }
        : { is_carousel_item: "true", image_url: u });
      await waitFinished(child);
      children.push(child);
    }
    return publishContainer(await createContainer({
      media_type: "CAROUSEL", children: children.join(","), caption }));
  }
  throw new Error(`Tipo desconhecido: ${kind}`);
}

// CLI simples: --url X --caption Y --urls A B C
const [kind, ...rest] = process.argv.slice(2);
const opts = { urls: [] };
for (let i = 0; i < rest.length; i++) {
  if (rest[i] === "--url") opts.url = rest[++i];
  else if (rest[i] === "--caption") opts.caption = rest[++i];
  else if (rest[i] === "--urls") while (rest[i + 1] && !rest[i + 1].startsWith("--")) opts.urls.push(rest[++i]);
}
try {
  const mediaId = await publish(kind, opts);
  console.log(`Publicado! media_id=${mediaId}`);
} catch (err) {
  console.error(err.message);
  process.exit(1);
}
