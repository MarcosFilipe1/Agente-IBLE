import { readFileSync } from "node:fs";
const env = Object.fromEntries(
  readFileSync(".env", "utf8").split(/\r?\n/)
    .filter(l => l.includes("="))
    .map(l => { const i = l.indexOf("="); return [l.slice(0, i).trim(), l.slice(i + 1).trim()]; })
);
const url = `https://graph.facebook.com/v25.0/${env.INSTAGRAM_USER_ID}?fields=username,name`;
const res = await fetch(url, { headers: { Authorization: `Bearer ${env.INSTAGRAM_ACCESS_TOKEN}` } });
console.log(res.status, await res.text());
