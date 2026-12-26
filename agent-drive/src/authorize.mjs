import http from "node:http";
import { randomUUID } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { google } from "googleapis";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const envPath = path.join(root, ".env");
const scope = "https://www.googleapis.com/auth/drive";

function readEnv(content) {
  const values = {};
  for (const raw of content.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const index = line.indexOf("=");
    values[line.slice(0, index).trim()] = line.slice(index + 1).trim();
  }
  return values;
}

let original;
try {
  original = await readFile(envPath, "utf8");
} catch (error) {
  if (error.code !== "ENOENT") throw error;
  throw new Error("Crie agent-drive/.env a partir de .env.example antes de autorizar.");
}

const env = readEnv(original);
if (!env.GOOGLE_CLIENT_ID || !env.GOOGLE_CLIENT_SECRET) {
  throw new Error("Preencha GOOGLE_CLIENT_ID e GOOGLE_CLIENT_SECRET em agent-drive/.env.");
}

const server = http.createServer();
server.listen(0, "127.0.0.1");
await new Promise((resolve, reject) => {
  server.once("listening", resolve);
  server.once("error", reject);
});

const address = server.address();
const redirectUri = `http://127.0.0.1:${address.port}/oauth2callback`;
const oauth = new google.auth.OAuth2(env.GOOGLE_CLIENT_ID, env.GOOGLE_CLIENT_SECRET, redirectUri);
const { codeVerifier, codeChallenge } = await oauth.generateCodeVerifierAsync();
const state = randomUUID();
const authUrl = oauth.generateAuthUrl({
  access_type: "offline",
  prompt: "consent",
  scope: [scope],
  state,
  code_challenge: codeChallenge,
  code_challenge_method: "S256",
});

console.log("Entre na conta Gmail dedicada do IBLE e autorize a leitura e o arquivamento de artes no Drive:");
console.log(authUrl);
console.log("Aguardando a conclusão OAuth no navegador...");

const timeout = setTimeout(() => {
  console.error("Autorização expirou. Execute npm run drive:auth novamente.");
  server.close();
  process.exit(1);
}, 5 * 60_000);

server.on("request", async (req, res) => {
  const url = new URL(req.url, redirectUri);
  if (url.pathname !== "/oauth2callback") {
    res.writeHead(404).end("Not found");
    return;
  }
  if (url.searchParams.get("state") !== state) {
    res.writeHead(400, { "Content-Type": "text/plain; charset=utf-8" }).end("Estado OAuth inválido.");
    return;
  }
  const code = url.searchParams.get("code");
  if (!code) {
    res.writeHead(400, { "Content-Type": "text/plain; charset=utf-8" }).end("Autorização cancelada.");
    console.error("O Google não retornou um código de autorização.");
    clearTimeout(timeout);
    server.close();
    process.exitCode = 1;
    return;
  }

  try {
    const { tokens } = await oauth.getToken({ code, codeVerifier });
    const refreshToken = tokens.refresh_token || env.GOOGLE_REFRESH_TOKEN;
    if (!refreshToken) throw new Error("O Google não retornou refresh token; execute a autorização novamente.");
    const updated = { ...env, GOOGLE_REFRESH_TOKEN: refreshToken, GOOGLE_REDIRECT_URI: "http://127.0.0.1" };
    const lines = original.split(/\r?\n/).filter((line) => !/^\s*(GOOGLE_REFRESH_TOKEN|GOOGLE_REDIRECT_URI)\s*=/.test(line));
    lines.push(`GOOGLE_REDIRECT_URI=${updated.GOOGLE_REDIRECT_URI}`, `GOOGLE_REFRESH_TOKEN=${updated.GOOGLE_REFRESH_TOKEN}`);
    await writeFile(envPath, `${lines.join("\n").replace(/\n+$/, "")}\n`, { mode: 0o600 });
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" }).end("<h2>Google Drive conectado ao IBLE.</h2><p>Você pode fechar esta aba.</p>");
    console.log("Autorização concluída. Refresh token salvo no .env local do IBLE.");
  } catch (error) {
    res.writeHead(500, { "Content-Type": "text/plain; charset=utf-8" }).end("Falha ao concluir autorização. Veja o terminal do IBLE.");
    console.error(`Falha OAuth: ${error.message}`);
    process.exitCode = 1;
  } finally {
    clearTimeout(timeout);
    server.close();
  }
});
