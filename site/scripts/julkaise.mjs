// Julkaisee out/sivu/ Vercel Blobiin (polku sivu/...) ja pyytää sivua lataamaan aineiston uudelleen.
// Ajetaan viikkoajon lopuksi (hakkuuvahti paivitys --julkaise) tai käsin: node site/scripts/julkaise.mjs
//
// Avaimet: BLOB_READ_WRITE_TOKEN (site/.env.local, `vercel env pull`), REVALIDATE_SECRET ja SITE_URL
// (~/.config/hakkuuvahti/secrets.env). Avaimia ei tallenneta repoon.
import { del, list, put } from "@vercel/blob";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { homedir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
for (const f of [path.join(here, "..", ".env.local"), path.join(homedir(), ".config", "hakkuuvahti", "secrets.env")]) {
  if (existsSync(f)) process.loadEnvFile(f);
}
const SRC = process.argv[2] ?? path.join(here, "..", "..", "out", "sivu");
const PREFIX = "sivu/";
// Samat nimet kirjoitetaan viikoittain uudelleen: lyhyt välimuisti, jotta päivitys näkyy heti (minimi 60 s)
const MAX_AGE = 60;

function walk(dir, rel = "") {
  return readdirSync(dir).flatMap((n) => {
    const p = path.join(dir, n), r = rel ? `${rel}/${n}` : n;
    return statSync(p).isDirectory() ? walk(p, r) : [r];
  });
}

async function pool(items, n, fn) {
  const queue = [...items];
  await Promise.all(Array.from({ length: n }, async () => { while (queue.length) await fn(queue.shift()); }));
}

if (!process.env.BLOB_READ_WRITE_TOKEN) throw new Error("BLOB_READ_WRITE_TOKEN puuttuu (cd site && npx vercel env pull)");
if (!existsSync(path.join(SRC, "halytykset.json"))) throw new Error(`${SRC}: ei aineistoa (aja hakkuuvahti export)`);

const files = walk(SRC);
let base = null;
await pool(files, 8, async (rel) => {
  const r = await put(PREFIX + rel, readFileSync(path.join(SRC, rel)), {
    access: "public", addRandomSuffix: false, allowOverwrite: true, cacheControlMaxAge: MAX_AGE,
    contentType: rel.endsWith(".json") ? "application/json; charset=utf-8" : "image/jpeg",
  });
  if (rel === "halytykset.json") base = r.url.slice(0, -"halytykset.json".length).replace(/\/$/, "");
});
console.log(`lähetetty ${files.length} tiedostoa`);

// Poistuneet alueet ja kuvat
const keep = new Set(files.map((f) => PREFIX + f));
const stale = [];
let cursor;
do {
  const page = await list({ prefix: PREFIX, cursor });
  stale.push(...page.blobs.filter((b) => !keep.has(b.pathname)).map((b) => b.url));
  cursor = page.hasMore ? page.cursor : undefined;
} while (cursor);
if (stale.length) await del(stale);
console.log(`poistettu ${stale.length} vanhentunutta tiedostoa`);
console.log(`DATA_URL=${base}`);

const site = process.env.SITE_URL, secret = process.env.REVALIDATE_SECRET;
if (site && secret) {
  // Blobin reunavälimuisti voi palvella vanhaa versiota MAX_AGE sekuntia
  console.log(`odotetaan ${MAX_AGE + 5} s ennen sivun päivitystä`);
  await new Promise((r) => setTimeout(r, (MAX_AGE + 5) * 1000));
  const res = await fetch(`${site.replace(/\/$/, "")}/api/revalidate`, { method: "POST", headers: { Authorization: `Bearer ${secret}` } });
  console.log(`sivun päivitys: HTTP ${res.status}`);
  if (!res.ok) process.exitCode = 1;
} else {
  console.log("SITE_URL tai REVALIDATE_SECRET puuttuu: sivua ei päivitetty");
}
