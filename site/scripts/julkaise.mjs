// Julkaisee out/sivu/ Vercel Blobiin (polku sivu/...) ja pyytää sivua lataamaan aineiston uudelleen.
// Ajetaan viikkoajon lopuksi (hakkuuvahti paivitys --julkaise) tai käsin: node site/scripts/julkaise.mjs
//
// Vercel Blobin Hobby-tasolla on 2 000 Advanced Operationia (put/copy/list) kuukaudessa. Siksi lähetetään vain
// tiedostot, joiden sisältö on muuttunut edellisestä julkaisusta (out/.julkaisu.json), ja poistettavat lasketaan
// samasta luettelosta ilman list()-kutsua (del() on ilmainen). --kaikki pakottaa täyden lähetyksen,
// --kuiva näyttää operaatiomäärän lähettämättä mitään.
//
// Avaimet: BLOB_READ_WRITE_TOKEN (site/.env.local, `vercel env pull`), REVALIDATE_SECRET ja SITE_URL
// (~/.config/hakkuuvahti/secrets.env). Avaimia ei tallenneta repoon.
import { del, list, put } from "@vercel/blob";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
for (const f of [path.join(here, "..", ".env.local"), path.join(homedir(), ".config", "hakkuuvahti", "secrets.env")]) {
  if (existsSync(f)) process.loadEnvFile(f);
}
const flags = new Set(process.argv.slice(2).filter((a) => a.startsWith("--")));
const SRC = process.argv.slice(2).find((a) => !a.startsWith("--")) ?? path.join(here, "..", "..", "out", "sivu");
const MANIFEST = path.join(SRC, "..", ".julkaisu.json");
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

if (!existsSync(path.join(SRC, "halytykset.json"))) throw new Error(`${SRC}: ei aineistoa (aja hakkuuvahti export)`);

const sha = (rel) => createHash("sha256").update(readFileSync(path.join(SRC, rel))).digest("hex");
const files = walk(SRC);
const now = Object.fromEntries(files.map((rel) => [rel, sha(rel)]));
const prev = !flags.has("--kaikki") && existsSync(MANIFEST) ? JSON.parse(readFileSync(MANIFEST, "utf8")) : null;
const changed = prev?.files ? files.filter((rel) => prev.files[rel] !== now[rel]) : files;
// halytykset.json lähetetään aina: sen put()-vastauksesta saadaan DATA_URL ja sivu päivittyy varmasti
if (!changed.includes("halytykset.json")) changed.push("halytykset.json");
const listOps = prev?.files ? 0 : 1;
console.log(`${files.length} tiedostoa, ${changed.length} lähetetään (${changed.length + listOps}+ Advanced Operationia)`);
if (flags.has("--kuiva")) process.exit(0);
if (!process.env.BLOB_READ_WRITE_TOKEN) throw new Error("BLOB_READ_WRITE_TOKEN puuttuu (cd site && npx vercel env pull)");

let base = prev?.base ?? null;
const done = { ...(prev?.files ?? {}) };
const save = () => writeFileSync(MANIFEST, JSON.stringify({ base, files: done }));
try {
  await pool(changed, 8, async (rel) => {
    const r = await put(PREFIX + rel, readFileSync(path.join(SRC, rel)), {
      access: "public", addRandomSuffix: false, allowOverwrite: true, cacheControlMaxAge: MAX_AGE,
      contentType: rel.endsWith(".json") ? "application/json; charset=utf-8" : "image/jpeg",
    });
    done[rel] = now[rel];
    if (rel === "halytykset.json") base = r.url.slice(0, -"halytykset.json".length).replace(/\/$/, "");
  });
} finally {
  save(); // keskeytyneen ajon jo lähetetyt tiedostot jäävät muistiin, eikä niitä lähetetä uudelleen
}
console.log(`lähetetty ${changed.length} tiedostoa`);

// Poistuneet alueet ja kuvat: edellisen julkaisun luettelosta. Ensimmäisellä kerralla (ei luetteloa) list().
let stale;
if (prev?.files) {
  stale = Object.keys(prev.files).filter((rel) => !(rel in now)).map((rel) => `${base}/${rel}`);
} else {
  stale = [];
  let cursor;
  const keep = new Set(files.map((f) => PREFIX + f));
  do {
    const page = await list({ prefix: PREFIX, cursor });
    stale.push(...page.blobs.filter((b) => !keep.has(b.pathname)).map((b) => b.url));
    cursor = page.hasMore ? page.cursor : undefined;
  } while (cursor);
}
if (stale.length) await del(stale);
for (const rel of Object.keys(done)) if (!(rel in now)) delete done[rel];
save();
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
