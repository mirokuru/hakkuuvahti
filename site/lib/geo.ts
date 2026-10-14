import type { Geometry } from "./types";

type Ring = number[][];

export function rings(geom?: Geometry | null): Ring[] {
  if (!geom) return [];
  if (geom.type === "Polygon") return [(geom.coordinates as number[][][])[0]];
  if (geom.type === "MultiPolygon") return (geom.coordinates as number[][][][]).map((p) => p[0]);
  return [];
}

/** Paikallinen tasoprojektio (km) ja yhteinen sovitus useammalle geometrialle. */
export function frameFor(geoms: (Geometry | null | undefined)[], W: number, H: number, padFrac = 0.06) {
  const all = geoms.flatMap(rings);
  if (!all.length) return null;
  const lat0 = (all[0][0][1] * Math.PI) / 180, kx = Math.cos(lat0) * 111.32, ky = 110.57;
  let mnx = Infinity, mny = Infinity, mxx = -Infinity, mxy = -Infinity;
  for (const r of all) for (const [lo, la] of r) {
    const x = lo * kx, y = -la * ky;
    mnx = Math.min(mnx, x); mxx = Math.max(mxx, x); mny = Math.min(mny, y); mxy = Math.max(mxy, y);
  }
  const sw = Math.max(mxx - mnx, 0.05), sh = Math.max(mxy - mny, 0.05);
  const s = Math.min(W / (sw * (1 + 2 * padFrac)), H / (sh * (1 + 2 * padFrac)));
  const ox = (W - sw * s) / 2, oy = (H - sh * s) / 2;
  const P = ([lo, la]: number[]) => [(lo * kx - mnx) * s + ox, (-la * ky - mny) * s + oy];
  const path = (geom?: Geometry | null) =>
    rings(geom).map((r) => r.map((p, i) => (i ? "L" : "M") + P(p).map((v) => v.toFixed(1)).join(" ")).join("") + "Z").join("");
  return { P, s, path };
}

export function scaleBarKm(s: number, W: number): number {
  const steps = [0.1, 0.2, 0.5, 1, 2, 5, 10];
  return steps.filter((k) => k * s <= W * 0.45).pop() || 0.1;
}

export type ThumbData = { d: string; km: number; s: number };
export const THUMB = { W: 100, H: 100 };

/** Pienoiskuvan polku valmiiksi palvelimella (geometriaa ei lähetetä selaimeen); alle 0,5 px:n
 *  välein olevat pisteet harvennetaan. */
export function thumbData(geom?: Geometry | null): ThumbData | null {
  const f = frameFor([geom], THUMB.W, THUMB.H - 14, 0.08);
  if (!f) return null;
  const d = rings(geom).map((r) => {
    const pts: number[][] = [];
    for (const p of r.map(f.P)) {
      const q = pts[pts.length - 1];
      if (!q || Math.abs(p[0] - q[0]) + Math.abs(p[1] - q[1]) >= 0.5) pts.push(p);
    }
    return pts.map((p, i) => (i ? "L" : "M") + p.map((v) => v.toFixed(1)).join(" ")).join("") + "Z";
  }).join("");
  return { d, km: scaleBarKm(f.s, THUMB.W), s: f.s };
}
