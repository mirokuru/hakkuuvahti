"use client";
// Etusivun kartta ja kattavuus (siirretty AlertLististä 14.10.2026)
import { useRouter } from "next/navigation";
import { hanke, isHigh, sitePath } from "@/lib/fmt";
import suomi from "@/lib/suomi.json";
import type { CardAlert, Kattavuus, KohdeLyhyt } from "@/lib/types";

export function Coverage({ k }: { k: Kattavuus }) {
  const n = k.analysoitu.length, all = k.alueita;
  return (
    <div className="coverage">
      <div><b>{n} / {all}</b> hankealuetta analysoitu</div>
      <div className="bar" role="img" aria-label={`${n} / ${all} analysoitu`}><i style={{ width: `${((100 * n) / Math.max(1, all)).toFixed(1)}%` }} /></div>
      {k.odottaa.length > 0 && (
        <details>
          <summary>Odottaa analyysia ({k.odottaa.length})</summary>
          <ul>{k.odottaa.map((o) => <li key={o.alue}>{o.nimi}</li>)}</ul>
        </details>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- yleiskartta (ETRS-TM35FIN, km)
export type AreaDot = { alue: string; nimi: string; km: [number, number]; n: number; high: boolean };
const MAP = { x0: 60, x1: 760, y0: 6600, y1: 7800, w: 600, h: 1220 };
const px = ([x, y]: number[]) => [((x - MAP.x0) / (MAP.x1 - MAP.x0)) * MAP.w, ((MAP.y1 - y) / (MAP.y1 - MAP.y0)) * MAP.h];
const LAND = (suomi as { coordinates: number[][][][] }).coordinates.map(
  (poly) => poly[0].map((p, i) => (i ? "L" : "M") + px(p).map((v) => v.toFixed(1)).join(" ")).join("") + "Z");

export function areasOf(alerts: CardAlert[], byKohde: Map<string, KohdeLyhyt>): Map<string, AreaDot> {
  const out = new Map<string, AreaDot>();
  for (const a of alerts) {
    if (!a.keskipiste_km) continue;
    const cur = out.get(a.alue) || { alue: a.alue, nimi: hanke(a)?.nimi || a.alue, km: byKohde.get(a.alue)?.keskipiste_km || a.keskipiste_km, n: 0, high: false };
    cur.n += 1;
    cur.high ||= isHigh(a);
    out.set(a.alue, cur);
  }
  return out;
}

export function FinlandMap({ areas }: { areas: AreaDot[] }) {
  const router = useRouter();
  const list = [...areas].sort((a, b) => Number(a.high) - Number(b.high)); // korkeat päällimmäisiksi
  return (
    <figure className="map">
      <svg viewBox={`0 0 ${MAP.w} ${MAP.h}`} role="img" aria-label="Suomen kartta, jossa hälytysalueet pisteinä">
        {LAND.map((d, i) => <path key={i} d={d} className="land" />)}
        {list.map((ar) => {
          const [x, y] = px(ar.km);
          const go = () => router.push(sitePath(ar.alue));
          return (
            <circle key={ar.alue} cx={x.toFixed(1)} cy={y.toFixed(1)} r={9 + Math.min(8, ar.n * 1.2)} tabIndex={0} role="link"
              className={`dot ${ar.high ? "high" : "follow"}`} aria-label={`${ar.nimi}: ${ar.n} hälytystä, avaa kohde`}
              onClick={go} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } }}>
              <title>{`${ar.nimi} · ${ar.n} hälytystä`}</title>
            </circle>
          );
        })}
      </svg>
      <figcaption>Pisteen väri kertoo alueen vakavimman hälytyksen prioriteetin. Napauta pistettä avataksesi kohteen.</figcaption>
    </figure>
  );
}
