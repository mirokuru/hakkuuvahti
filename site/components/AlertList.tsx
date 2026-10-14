"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { fmtD, hanke, isHigh, LEVELS, sitePath, sortAlerts } from "@/lib/fmt";
import suomi from "@/lib/suomi.json";
import { STATES, type Tilat } from "@/lib/tilat-yhteiset";
import type { CardAlert, Kattavuus, KohdeLyhyt } from "@/lib/types";
import { AlertCard } from "./AlertCard";

type Filters = { prio: string; level: string; state: string; q: string };
const ALL: Filters = { prio: "all", level: "all", state: "all", q: "" };

export function AlertList({ alerts, kohteet, kattavuus, tilat }: { alerts: CardAlert[]; kohteet: KohdeLyhyt[]; kattavuus: Kattavuus | null; tilat: Tilat }) {
  const [f, setF] = useState<Filters>(ALL);
  const byKohde = useMemo(() => new Map(kohteet.map((k) => [k.alue, k])), [kohteet]);
  const areas = useMemo(() => areasOf(alerts, byKohde), [alerts, byKohde]);
  const situs = kohteet.flatMap((k) => k.tilanteet.map((t) => ({ t, k })));
  const visible = useMemo(() => {
    const q = f.q.trim().toLowerCase();
    const lv = LEVELS.find((l) => l.key === f.level);
    return sortAlerts(alerts.filter((a) =>
      (f.prio === "all" || (f.prio === "high") === isHigh(a)) &&
      (!lv || lv.test(a)) &&
      (f.state === "all" || (tilat[a.id]?.tila || "uusi") === f.state) &&
      (!q || [a.alue, a.otsikko, hanke(a)?.nimi, hanke(a)?.kunta].filter(Boolean).join(" ").toLowerCase().includes(q))));
  }, [alerts, f, tilat]);
  const quiet = kohteet.filter((k) => !areas.has(k.alue)).sort((a, b) => (a.nimi || a.alue).localeCompare(b.nimi || b.alue, "fi"));

  return (
    <div className="layout">
      <aside className="side">
        <div className="counts">
          <div><b>{alerts.filter(isHigh).length}</b><span>korkea prioriteetti</span></div>
          <div><b>{alerts.filter((a) => !isHigh(a)).length}</b><span>seurannassa</span></div>
          <div><b>{areas.size}</b><span>aluetta, joilla hälytyksiä</span></div>
          <div><b>{situs.length}</b><span>havaittua tilannetta</span></div>
        </div>
        {kattavuus && <Coverage k={kattavuus} />}
        <FinlandMap areas={[...areas.values()]} />
        <div className="filters">
          <div>
            <label className="fl" htmlFor="q">Hae aluetta tai hanketta</label>
            <input type="search" id="q" placeholder="esim. Kajaani" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
          </div>
          <Seg label="Prioriteetti" value={f.prio} set={(prio) => setF({ ...f, prio })}
            opts={[["all", "Kaikki"], ["high", "Korkea"], ["follow", "Seuranta"]]} />
          <Seg label="Hälytystaso" value={f.level} set={(level) => setF({ ...f, level })}
            opts={[["all", "Kaikki"], ...LEVELS.map((l) => [l.key, l.label] as [string, string])]} />
          <Seg label="Käsittely" value={f.state} set={(state) => setF({ ...f, state })} opts={[["all", "Kaikki"], ...STATES]} />
        </div>
      </aside>

      <main className="list">
        {situs.length > 0 && (
          <section className="situ">
            <h2>Havaitut tilanteet</h2>
            <p className="small">Havaintojen yhdistelmiä, joista voi pyytää asiakirjoja tai viranomaisen arvion. Kohdenäkymässä on viestipohjat.</p>
            <ul className="ev">
              {situs.map(({ t, k }) => (
                <li key={t.id}><Link href={sitePath(k.alue)}>{t.otsikko}</Link><span className="src">{fmtD(t.pvm)}</span></li>
              ))}
            </ul>
          </section>
        )}
        {quiet.length > 0 && (
          <section className="situ">
            <h2>Tarkastetut alueet ilman hälytyksiä</h2>
            <p className="small">Alueet on analysoitu, mutta niistä ei ole nyt hälytyksiä. Kohdenäkymässä näkyvät kuvat ja takautuva aikajana.</p>
            <ul className="ev">
              {quiet.map((k) => (
                <li key={k.alue}><Link href={sitePath(k.alue)}>{k.nimi || k.alue}</Link><span className="src">{[k.kunta, k.vaihe].filter(Boolean).join(" · ")}</span></li>
              ))}
            </ul>
          </section>
        )}
        <div className="listhead"><h2>Hälytykset</h2><span className="eyebrow">{visible.length} / {alerts.length}</span></div>
        {!alerts.length && <div className="empty">Hälytyksiä ei vielä ole. Kun Hakkuuvahti analysoi alueen, sen hälytykset ilmestyvät tähän.</div>}
        {alerts.length > 0 && !visible.length && (
          <div className="empty">Mikään hälytys ei vastaa valintoja. <button type="button" className="chip" onClick={() => setF(ALL)}>Näytä kaikki</button></div>
        )}
        <div className="cards">{visible.map((a) => <AlertCard key={a.id} a={a} inSite={false} tila={tilat[a.id]} />)}</div>
      </main>
    </div>
  );
}

function Seg({ label, value, set, opts }: { label: string; value: string; set: (v: string) => void; opts: [string, string][] }) {
  return (
    <div>
      <span className="fl">{label}</span>
      <div className="seg" role="group" aria-label={label}>
        {opts.map(([v, l]) => <button key={v} type="button" aria-pressed={value === v} onClick={() => set(v)}>{l}</button>)}
      </div>
    </div>
  );
}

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
