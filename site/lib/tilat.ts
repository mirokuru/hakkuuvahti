import "server-only";
import { cacheLife, cacheTag } from "next/cache";
import { db } from "./db";
import type { Tilat } from "./tilat-yhteiset";

export const TILAT_TAG = "tilat";

/** Käsittelytilat kaikille näkyvinä (ilman muokkaajan nimeä). Tallennus mitätöi tagin (app/actions.ts). */
export async function getTilat(): Promise<Tilat> {
  "use cache";
  cacheLife("days");
  cacheTag(TILAT_TAG);
  if (!process.env.DATABASE_URL) return {};
  const { rows } = await db().query<{ halytys: string; tila: string; huomio: string; muokattu: Date }>(
    "select halytys, tila, huomio, muokattu from tila");
  return Object.fromEntries(rows.map((r) => [r.halytys, { tila: r.tila, huomio: r.huomio, muokattu: r.muokattu.toISOString() }]));
}
