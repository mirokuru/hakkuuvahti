"use client";
// Etusivu (14.10.2026): tiivis lista kohteittain (oletus) tai hälytyksittäin, suodattimet listan yläpuolella,
// puhelimella suodatinpaneeli.
import Link from "next/link";
import { useMemo, useState } from "react";
import { alertAnchor, areaText, fmtD, fmtHa, hanke, isHigh, karttapaikka, sitePath, sortAlerts, TAG } from "@/lib/fmt";
import { STATES, stateLabel, type Tilat } from "@/lib/tilat-yhteiset";
import type { CardAlert, Kattavuus, KohdeLyhyt } from "@/lib/types";
import { areasOf, Coverage, FinlandMap } from "./Kartta";
import { LuontoarvoList } from "./Luontoarvot";
import { Palaute } from "./Palaute";
import { StatusBox } from "./StatusBox";
import { Thumb } from "./Thumb";

const YVA_LABEL: Record<string, string> = {
  paattynyt: "YVA päättynyt", ei_tarvita: "YVA:ta ei sovelleta", kaynnissa: "YVA kesken", ei_tietoa: "YVA-tila ei tiedossa",
};

/** YVA-tila listariville; ei toisteta, jos yhden hankkeen alueella vaihe jo kertoo sen ("YVA vireillä").
 * Usean hankkeen alueella kerrotaan, monenko hankkeen tila on kyseessä. */
function yvaLabel(k?: KohdeLyhyt): string | null {
  if (!k?.yva_tila) return null;
  const monta = (k.hankkeita ?? 1) > 1;
  if (!monta && /^YVA/.test(k.vaihe || "")) return null;
  const label = YVA_LABEL[k.yva_tila];
  if (!label) return null;
  return monta && k.yva_tila !== "ei_tietoa" ? `${label} (${k.yva_hankkeita}/${k.hankkeita} hankkeesta)` : label;
}

type Mode = "halytykset" | "kohteet";
type F = { prio: string; kind: string; state: string; luonto: string; q: string; uudet: boolean };
const ALL: F = { prio: "all", kind: "all", state: "all", luonto: "all", q: "", uudet: false };
const LUONTO: Record<string, (a: CardAlert) => boolean> = {
  suojeltu: (a) => !!a.korotukset?.includes("luontoarvo"),
  mika_tahansa: (a) => !!a.luontoarvot?.lajit.length,
  pienvesi: (a) => !!a.korotukset?.includes("pienvesi"),
};

// Selkokieliset lajit tasonumeroiden sijaan; tason tunnus jää pieneksi merkinnäksi
const KINDS: { key: string; label: string; code: string; test: (a: CardAlert) => boolean }[] = [
  { key: "yva", label: "Lähellä YVA-rajaa", code: "4", test: (a) => a.taso === 4 },
  { key: "pysyva", label: "Ei metsity uudelleen", code: "B", test: (a) => a.taso === 5 },
  { key: "merkit", label: "Raivauksen merkkejä", code: "2", test: (a) => a.taso === 2 },
  { key: "ilmoitus", label: "Metsänkäyttöilmoitus", code: "1", test: (a) => a.taso === 1 && a.tyyppi === "paperisignaali" },
  { key: "lupa", label: "Rakentamislupa", code: "1", test: (a) => a.tyyppi === "lupasignaali" },
  { key: "luontokohde", label: "Luontokohde muuttunut", code: "L", test: (a) => a.tyyppi === "luontokohde" },
];
const kindOf = (a: CardAlert) => KINDS.find((k) => k.test(a)) ?? KINDS[3];

const DAY = 864e5;
/** Uusi = työkalu näki hälytyksen ensimmäisen kerran viikon sisällä viimeisimmästä päivityksestä. */
const isNew = (a: CardAlert, latest: number) => !!a.tyokalu_nki_ensin && latest - Date.parse(a.tyokalu_nki_ensin) < 7 * DAY;

// Kaikissa saman tyypin hälytyksissä toistuvat yleisselitykset: näytetään taitettuna "Taustaa"
const GENERIC = [/^YVA-lain/, /^Yhtenäisyyden arvioi/, /^Avoin aineisto ei kerro/, /^Pikselikoko/, /^Puuttuminen ei yksin/,
  /^Ilmoitukset ovat aikomuksia/, /^Hidas vihertyminen/, /^Yläraja sisältää/, /^Lupa kertoo/, /^Tunnistus on herkkä/];
function splitText(s: string): [string, string] {
  const parts = s.split(/(?<=[.!?])\s+(?=[A-ZÅÄÖ])/);
  const main = parts.filter((p) => !GENERIC.some((r) => r.test(p)));
  const bg = parts.filter((p) => GENERIC.some((r) => r.test(p)));
  return [main.join(" "), bg.join(" ")];
}
const shortTitle = (a: CardAlert) => a.otsikko.replace(/\s*\([^()]*\)\s*$/, "");

export function Etusivu({ alerts, kohteet, kattavuus, tilat }: {
  alerts: CardAlert[]; kohteet: KohdeLyhyt[]; kattavuus: Kattavuus | null; tilat: Tilat;
}) {
  const [mode, setMode] = useState<Mode>("kohteet");
  const [f, setF] = useState<F>(ALL);
  const [panel, setPanel] = useState(false);
  const [map, setMap] = useState(true);
  const latest = useMemo(() => Math.max(0, ...alerts.map((a) => Date.parse(a.viety || "") || 0)), [alerts]);
  const byKohde = useMemo(() => new Map(kohteet.map((k) => [k.alue, k])), [kohteet]);
  const areas = useMemo(() => areasOf(alerts, byKohde), [alerts, byKohde]);
  const situs = kohteet.flatMap((k) => k.tilanteet.map((t) => ({ t, k }))).sort((a, b) => String(b.t.pvm).localeCompare(String(a.t.pvm)));
  const nNew = alerts.filter((a) => isNew(a, latest)).length;
  const visible = useMemo(() => {
    const q = f.q.trim().toLowerCase();
    const kind = KINDS.find((k) => k.key === f.kind);
    return sortAlerts(alerts.filter((a) =>
      (f.prio === "all" || (f.prio === "high") === isHigh(a)) &&
      (!kind || kind.test(a)) &&
      (f.state === "all" || (tilat[a.id]?.tila || "uusi") === f.state) &&
      (f.luonto === "all" || LUONTO[f.luonto](a)) &&
      (!f.uudet || isNew(a, latest)) &&
      (!q || [a.alue, a.otsikko, hanke(a)?.nimi, hanke(a)?.kunta].filter(Boolean).join(" ").toLowerCase().includes(q))));
  }, [alerts, f, tilat, latest]);
  const active = [f.prio, f.kind, f.state, f.luonto].filter((v) => v !== "all").length + Number(f.uudet);

  return (
    <div className="lz">
      <section className="lz-sum" aria-label="Yhteenveto">
        <div><b>{alerts.length}</b> hälytystä <b>{areas.size}</b> alueella</div>
        <div><b>{alerts.filter(isHigh).length}</b> korkealla prioriteetilla</div>
        <div><b>{situs.length}</b> selvitettävää tilannetta</div>
        {kattavuus && <div><b>{kattavuus.analysoitu.length}/{kattavuus.alueita}</b> hankealuetta analysoitu</div>}
        <button type="button" className={`lz-new ${f.uudet ? "on" : ""}`} aria-pressed={f.uudet} onClick={() => setF({ ...f, uudet: !f.uudet })}>
          <b>{nNew}</b> uutta 7 vrk:n aikana
        </button>
      </section>

      <div className="lz-grid">
        <main className="lz-main">
          {situs.length > 0 && <Situations situs={situs} />}

          <div className="lz-bar">
            <div className="lz-search">
              <input type="search" aria-label="Hae aluetta, kuntaa tai hanketta" placeholder="Hae aluetta, kuntaa tai hanketta"
                value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
              <button type="button" className="lz-fbtn" aria-expanded={panel} onClick={() => setPanel(!panel)}>
                Suodattimet{active ? ` (${active})` : ""}
              </button>
            </div>
            <div className={`lz-filters ${panel ? "open" : ""}`}>
              <Chips label="Prioriteetti" value={f.prio} set={(prio) => setF({ ...f, prio })} opts={[["all", "Kaikki"], ["high", "Korkea"], ["follow", "Seuranta"]]} />
              <Chips label="Laji" value={f.kind} set={(kind) => setF({ ...f, kind })} opts={[["all", "Kaikki"], ...KINDS.map((k) => [k.key, k.label] as [string, string])]} />
              <Chips label="Luontoarvot" value={f.luonto} set={(luonto) => setF({ ...f, luonto })} opts={[["all", "Kaikki"], ["suojeltu", "Liite IV tai erityisesti suojeltava"], ["mika_tahansa", "Mikä tahansa havainto"], ["pienvesi", "Lähde tai luonnontilainen puro"]]} />
              <Chips label="Käsittely" value={f.state} set={(state) => setF({ ...f, state })} opts={[["all", "Kaikki"], ...STATES]} />
              {active > 0 && <button type="button" className="linkbtn" onClick={() => setF({ ...ALL, q: f.q })}>Tyhjennä valinnat</button>}
            </div>
          </div>

          <div className="lz-head">
            <div className="lz-chips lz-mode" role="group" aria-label="Näkymä">
              <button type="button" aria-pressed={mode === "kohteet"} onClick={() => setMode("kohteet")}>Kohteittain</button>
              <button type="button" aria-pressed={mode === "halytykset"} onClick={() => setMode("halytykset")}>Hälytyksittäin</button>
            </div>
            <span className="eyebrow">{visible.length} / {alerts.length} hälytystä</span>
          </div>
          {!visible.length && <div className="empty">Mikään hälytys ei vastaa valintoja. <button type="button" className="chip" onClick={() => setF(ALL)}>Näytä kaikki</button></div>}
          {mode === "halytykset"
            ? <ul className="lz-list">{visible.map((a) => <li key={a.id}><Row a={a} tilat={tilat} latest={latest} showPlace /></li>)}</ul>
            : <Sites alerts={visible} byKohde={byKohde} tilat={tilat} latest={latest} />}
        </main>

        <aside className="lz-side">
          <button type="button" className="lz-mapbtn linkbtn" aria-expanded={map} onClick={() => setMap(!map)}>{map ? "Piilota kartta" : "Näytä kartta"}</button>
          <div className={`lz-map ${map ? "open" : ""}`}><FinlandMap areas={[...areas.values()]} /></div>
          {kattavuus && <Coverage k={kattavuus} />}
        </aside>
      </div>
    </div>
  );
}

function Chips({ label, value, set, opts }: { label: string; value: string; set: (v: string) => void; opts: [string, string][] }) {
  return (
    <div className="lz-chips" role="group" aria-label={label}>
      <span className="fl">{label}</span>
      {opts.map(([v, l]) => <button key={v} type="button" aria-pressed={value === v} onClick={() => set(v)}>{l}</button>)}
    </div>
  );
}

function Situations({ situs }: { situs: { t: KohdeLyhyt["tilanteet"][number]; k: KohdeLyhyt }[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? situs : situs.slice(0, 4);
  return (
    <section className={`lz-situ ${all ? "all" : ""}`}>
      <h2>Mitä kannattaa selvittää nyt</h2>
      <p className="small">Havaintojen yhdistelmiä, joista voi pyytää asiakirjoja tai viranomaisen arvion. Kohdesivulla on valmiit viestipohjat.</p>
      <ul>
        {shown.map(({ t, k }) => (
          <li key={t.id}>
            <Link href={sitePath(k.alue)}>
              <span className="t">{t.otsikko.replace(/\s*\([^()]*\)\s*$/, "")}</span>
              <span className="m">{k.nimi || k.alue}{k.kunta ? `, ${k.kunta}` : ""} · {fmtD(t.pvm)}</span>
            </Link>
          </li>
        ))}
      </ul>
      {situs.length > 2 && <button type="button" className="linkbtn" onClick={() => setAll(!all)}>{all ? "Näytä vähemmän" : `Näytä kaikki ${situs.length}`}</button>}
    </section>
  );
}

function Row({ a, tilat, latest, showPlace }: { a: CardAlert; tilat: Tilat; latest: number; showPlace: boolean }) {
  const h = hanke(a);
  const k = kindOf(a);
  const t = tilat[a.id];
  const area = areaText(a);
  return (
    <details className={`lz-row ${isHigh(a) ? "high" : "follow"}`} id={alertAnchor(a.id)}>
      <summary>
        <span className="lz-kind"><i aria-hidden="true" />{k.label}</span>
        <span className="lz-title">{shortTitle(a)}</span>
        <span className="lz-meta">
          {showPlace && <span className="place">{h?.nimi || a.alue}{h?.kunta ? `, ${h.kunta}` : ""}</span>}
          {area && <span>{area}</span>}
          <span>{fmtD(a.tapahtuma_pvm)}</span>
        </span>
        <span className="lz-badges">
          {!isHigh(a) && <span className="prio follow">Seuranta</span>}
          {isNew(a, latest) && <span className="lz-badge new">Uusi</span>}
          {t && t.tila !== "uusi" && <span className="lz-badge st">{stateLabel(t.tila)}</span>}
        </span>
      </summary>
      <Detail a={a} tila={t} />
    </details>
  );
}

function Detail({ a, tila }: { a: CardAlert; tila?: Tilat[string] }) {
  const [main, bg] = splitText(a.kuvaus);
  const ev = a.todisteet || [];
  const kp = karttapaikka(a.keskipiste_km);
  const h = hanke(a);
  const facts: [string, string | null | undefined][] = [
    ["Pinta-ala", areaText(a)],
    ["Hankkeen vaihe", h?.vaihe_teksti],
    ["Tapahtuma", fmtD(a.tapahtuma_pvm)],
    ["Työkalu näki", fmtD(a.tyokalu_nki_ensin)],
    ["Laji", kindOf(a).code === "L" ? kindOf(a).label : `${kindOf(a).label} (taso ${kindOf(a).code})`],
  ];
  return (
    <div className="lz-detail">
      <div className="lz-dmain">
        <dl className="lz-facts">{facts.filter(([, v]) => v).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        {!!a.korotukset?.length && <div className="chips">{a.korotukset.map((k) => <span key={k} className="chip">{TAG[k] || k.replaceAll("_", " ")}</span>)}</div>}
        <p>{main}</p>
        <LuontoarvoList a={a} />
        <p className="next"><b>Jatkotoimi: </b>{a.jatkotoimi}</p>
        {bg && <details className="lz-bg"><summary>Taustaa ja tulkinta</summary><p>{bg}</p></details>}
        <details className="lz-bg">
          <summary>Todisteet ({ev.length}) ja menetelmä</summary>
          <ul className="ev">
            {ev.slice(0, 40).map((t, i) => <li key={i}><span>{t.kuvaus || ""}</span><span className="src">{[t.lahde, t.tunniste].filter(Boolean).join(" · ")}</span></li>)}
          </ul>
          <p className="method">{a.menetelma}</p>
        </details>
        <div className="links">
          <Link href={`${sitePath(a.alue)}#${alertAnchor(a.id)}`}>Avaa kohdesivu</Link>
          {kp && <a href={kp} target="_blank" rel="noopener">Kartalla (MML)</a>}
          <Palaute halytys={a.id} alue={a.alue} />
        </div>
      </div>
      <div className="thumb"><Thumb t={a.thumb} /><small>rajaus</small></div>
      <StatusBox id={a.id} tila={tila} />
    </div>
  );
}

function Sites({ alerts, byKohde, tilat, latest }: { alerts: CardAlert[]; byKohde: Map<string, KohdeLyhyt>; tilat: Tilat; latest: number }) {
  const groups = useMemo(() => {
    const m = new Map<string, CardAlert[]>();
    for (const a of alerts) m.set(a.alue, [...(m.get(a.alue) || []), a]);
    return [...m.entries()]; // alerts on jo järjestetty: ensimmäinen ryhmä = vakavin hälytys
  }, [alerts]);
  return (
    <ul className="lz-list">
      {groups.map(([alue, list]) => {
        const k = byKohde.get(alue);
        const h = hanke(list[0]);
        const hi = list.filter(isHigh).length;
        const nn = list.filter((a) => isNew(a, latest)).length;
        const maxHa = Math.max(0, ...list.map((a) => a.pinta_ala_vali_ha?.[1] ?? a.pinta_ala_ha ?? 0));
        return (
          <li key={alue}>
            <details className={`lz-row lz-site ${hi ? "high" : "follow"}`}>
              <summary>
                <span className="lz-kind"><i aria-hidden="true" />{[k?.kunta || h?.kunta, k?.vaihe || h?.vaihe_teksti, yvaLabel(k)].filter(Boolean).join(" · ")}</span>
                <span className="lz-title">{k?.nimi || h?.nimi || alue}</span>
                <span className="lz-meta">
                  <span>{list.length} hälytystä{hi && hi < list.length ? `, ${hi} korkea` : ""}</span>
                  <span>vakavin: {kindOf(list[0]).label}</span>
                  {maxHa > 0 && <span>enintään {fmtHa(maxHa)} ha</span>}
                </span>
                <span className="lz-badges">
                  {!hi && <span className="prio follow">Seuranta</span>}
                  {!!k?.tilanteet.length && <span className="lz-badge situ">{k.tilanteet.length} tilanne{k.tilanteet.length > 1 ? "tta" : ""}</span>}
                  {nn > 0 && <span className="lz-badge new">{nn} uutta</span>}
                </span>
              </summary>
              <div className="lz-sitebody">
                <Link className="lz-open" href={sitePath(alue)}>Avaa kohdesivu: kuvat, aikajana ja viestipohjat →</Link>
                <ul className="lz-list">{list.map((a) => <li key={a.id}><Row a={a} tilat={tilat} latest={latest} showPlace={false} /></li>)}</ul>
              </div>
            </details>
          </li>
        );
      })}
    </ul>
  );
}
