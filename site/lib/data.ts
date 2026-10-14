import "server-only";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { cacheLife, cacheTag } from "next/cache";
import type { Alert, Kattavuus, Kohde, KohdeLyhyt } from "./types";

// Aineisto: tuotannossa DATA_URL (Vercel Blob, hakemiston out/sivu kopio), kehityksessä paikallinen out/sivu.
// Viikkoajon jälkeen /api/revalidate mitätöi tagin "data", jolloin sivut generoidaan uudelleen.
export { DATA_TAG } from "./tag";
import { DATA_TAG } from "./tag";

function localDir(): string {
  return process.env.DATA_DIR ?? path.resolve(/*turbopackIgnore: true*/ process.cwd(), "..", "out", "sivu");
}

async function load<T>(rel: string): Promise<T | null> {
  const base = process.env.DATA_URL;
  if (base) {
    const res = await fetch(`${base.replace(/\/$/, "")}/${rel}`);
    if (res.status === 404) return null;
    if (!res.ok) throw new Error(`${rel}: HTTP ${res.status}`);
    return (await res.json()) as T;
  }
  try {
    return JSON.parse(await readFile(path.join(/*turbopackIgnore: true*/ localDir(), rel), "utf8")) as T;
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code === "ENOENT") return null;
    throw e;
  }
}

export async function getAlerts(): Promise<Alert[]> {
  "use cache";
  cacheLife("days");
  cacheTag(DATA_TAG);
  return (await load<Alert[]>("halytykset.json")) ?? [];
}

export async function getKohteet(): Promise<KohdeLyhyt[]> {
  "use cache";
  cacheLife("days");
  cacheTag(DATA_TAG);
  return (await load<KohdeLyhyt[]>("kohteet.json")) ?? [];
}

export async function getKohde(alue: string): Promise<Kohde | null> {
  "use cache";
  cacheLife("days");
  cacheTag(DATA_TAG);
  if (!/^[A-Za-z0-9_-]+$/.test(alue)) return null;
  return load<Kohde>(`kohteet/${alue}.json`);
}

export async function getKattavuus(): Promise<Kattavuus | null> {
  "use cache";
  cacheLife("days");
  cacheTag(DATA_TAG);
  return load<Kattavuus>("kattavuus.json");
}

/** Kuvan osoite: tuotannossa suoraan Blobista, kehityksessä reitin /data kautta. */
export function imageUrl(rel: string): string {
  const base = process.env.DATA_URL;
  return base ? `${base.replace(/\/$/, "")}/${rel}` : `/data/${rel}`;
}
