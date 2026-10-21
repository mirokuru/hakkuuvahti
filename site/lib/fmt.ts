import { thumbData } from "./geo";
import type { Alert, CardAlert } from "./types";

export const LEVELS: { key: string; label: string; test: (a: Pick<Alert, "taso" | "tyyppi">) => boolean }[] = [
  { key: "4", label: "4 · YVA-kynnys", test: (a) => a.taso === 4 },
  { key: "5", label: "B · Pysyvä", test: (a) => a.taso === 5 },
  { key: "2", label: "2 · Ensimmäiset merkit", test: (a) => a.taso === 2 },
  { key: "1p", label: "1 · Paperi", test: (a) => a.taso === 1 && a.tyyppi !== "lupasignaali" },
  { key: "1l", label: "1 · Lupa", test: (a) => a.tyyppi === "lupasignaali" },
  { key: "L", label: "Luontokohde", test: (a) => a.tyyppi === "luontokohde" },
];

type Lvl = Pick<Alert, "taso" | "tyyppi">;
export const levelName = (a: Lvl) =>
  a.tyyppi === "luontokohde" ? "Luontokohde · Kirjattu kuvio muuttunut" : a.taso === 4 ? "Taso 4 · YVA-kynnys" : a.taso === 5 ? "Taso B · Pysyvä muutos"
    : a.taso === 2 ? "Taso 2 · Ensimmäiset merkit" : a.tyyppi === "lupasignaali" ? "Taso 1 · Lupasignaali" : "Taso 1 · Paperisignaali";
export const shortLevel = (a: Lvl) =>
  a.tyyppi === "luontokohde" ? "Luontokohde" : a.taso === 4 ? "Taso 4" : a.taso === 5 ? "Taso B" : a.taso === 2 ? "Taso 2" : a.tyyppi === "lupasignaali" ? "Lupa" : "Taso 1";
const rank = (a: Lvl) => ({ 4: 0, 5: 1, 2: 2, 1: 3 } as Record<number, number>)[a.taso] ?? 4;

export const TAG: Record<string, string> = {
  yva_kesken: "YVA kesken rekisterin mukaan", ylittaa_200ha: "yli 200 ha", saattaa_ylittaa_200ha: "voi ylittää 200 ha",
  maankayttomuodon_muutos: "maankäyttömuodon muutos", hankkeen_sijainnilla: "hankkeen sijainnilla",
  luontoarvo: "suojeltu laji lähellä", luontokohde_muuttunut: "luontokohdekuvio muuttunut", kuvio_puuton: "luontokohdekuvio puuton", pienvesi: "lähde tai luonnontilainen puro", ei_ilmoitusta: "ei metsänkäyttöilmoitusta",
  hankevyohykkeella: "hankevyöhykkeellä", paljas_maa: "paljas maa", pysyva_muutos: "pysyvä muutos",
  metsamaalla: "metsämaalla", maisemaa_muuttava_toimenpide: "maisemaa muuttava toimenpide",
};
export const MONTHS = ["tammi", "helmi", "maalis", "huhti", "touko", "kesä", "heinä", "elo", "syys", "loka", "marras", "joulu"];

export const isHigh = (a: Pick<Alert, "prioriteetti">) => a.prioriteetti !== "seuranta";
export const hanke = (a: Pick<Alert, "hanke">) => (a.hanke && a.hanke[0]) || null;
export const sitePath = (alue: string) => `/kohde/${alue}`;
export const alertAnchor = (id: string) => `a-${id}`;

export function fmtD(s?: string | null): string {
  if (!s) return "";
  const d = new Date(String(s).length === 10 ? s + "T00:00:00Z" : s);
  return isNaN(d.getTime()) ? String(s) : `${d.getUTCDate()}.${d.getUTCMonth() + 1}.${d.getUTCFullYear()}`;
}
export function fmtHa(v?: number | null): string {
  if (v == null) return "";
  return v >= 10 ? Math.round(v).toLocaleString("fi-FI") : v.toLocaleString("fi-FI", { maximumFractionDigits: 1 });
}

export function sortAlerts<T extends Alert | CardAlert>(list: T[]): T[] {
  return [...list].sort((a, b) =>
    Number(!isHigh(a)) - Number(!isHigh(b)) || rank(a) - rank(b) || String(b.tapahtuma_pvm).localeCompare(String(a.tapahtuma_pvm)));
}

export function areaText(a: Pick<Alert, "pinta_ala_vali_ha" | "pinta_ala_ha" | "pinta_alan_lahde">): string | null {
  const v = a.pinta_ala_vali_ha;
  if (v && v[0] != null && v[1] != null && v[0] < v[1]) return `${fmtHa(v[0])}–${fmtHa(v[1])} ha ${a.pinta_alan_lahde}`;
  if (a.pinta_ala_ha != null) return `${fmtHa(a.pinta_ala_ha)} ha ${a.pinta_alan_lahde}`;
  return null;
}

/** MML Karttapaikka: n, e (ETRS-TM35FIN, m), zoom 1–13. */
export function karttapaikka(km?: [number, number] | null, zoom = 9): string | null {
  if (!km) return null;
  const u = new URL("https://asiointi.maanmittauslaitos.fi/karttapaikka/");
  u.search = new URLSearchParams({ lang: "fi", n: String(Math.round(km[1] * 1000)), e: String(Math.round(km[0] * 1000)), zoom: String(zoom) }).toString();
  return u.toString();
}

/** Muodostaa id:n samoin kuin export.doc_id (tilanteiden ja hälytysten viittaukset). */
export const docId = (s: string) => s.replace(/[^A-Za-z0-9_-]/g, "_");

/** Palvelimella: hälytys selaimelle ilman geometriaa. */
export function toCard({ geometria, ...a }: Alert): CardAlert {
  return { ...a, thumb: thumbData(geometria) };
}
