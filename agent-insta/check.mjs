import { readFileSync } from "node:fs";

for (const line of readFileSync(".env", "utf8").split("\n")) {
  const m = line.match(/^\s*([\w.]+)\s*=\s*(.*)\s*$/);
  if (m) process.env[m[1]] = m[2];
}

const host = process.env.GRAPH_HOST || "graph.facebook.com";
const version = process.env.GRAPH_VERSION || "v25.0";
const url = `https://${host}/${version}/${process.env.INSTAGRAM_USER_ID}/content_publishing_limit?fields=quota_usage,config&access_token=${process.env.INSTAGRAM_ACCESS_TOKEN}`;

const res = await fetch(url);
console.log("Status:", res.status);
console.log(await res.text());