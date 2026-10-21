import { areaText, fmtD, fmtHa, shortLevel } from "@/lib/fmt";
import { frameFor, scaleBarKm } from "@/lib/geo";
import type { Alert, Keskeytys, Kohde, Yva } from "@/lib/types";
import { ScaleBar } from "./Thumb";

export type Img = { src: string; kuvaus: string };

export function KeyFigures({ k, alerts }: { k: Kohde; alerts: Alert[] }) {
  const first = [...(k.aikajana || [])].sort((a, b) => a.pvm.localeCompare(b.pvm))[0];
  const by = (src: string) => alerts.filter((a) => a.taso === 4 && a.pinta_alan_lahde === src)
    .sort((a, b) => (b.pinta_ala_ha ?? 0) - (a.pinta_ala_ha ?? 0))[0];
  const l4i = by("ilmoitettu"), l4h = by("havaittu");
  const permits = alerts.filter((a) => a.tyyppi === "lupasignaali");
  const last = k.sarja ? k.sarja.vyohyke[k.sarja.vyohyke.length - 1] : null;
  const keys: [string, string][] = [];
  if (first) keys.push([fmtD(first.pvm), `ensimmäinen hälytys (${shortLevel(first).toLowerCase()}), jos työkalu olisi ollut käytössä`]);
  if (l4i) keys.push([`${fmtHa(l4i.pinta_ala_ha)} ha`, "maankäyttömuodon muutosta ilmoitettu yhtenäiselle alueelle (24 kk)"]);
  if (l4h) keys.push([(areaText(l4h) || "").replace(" havaittu", ""), "havaittua muutosta ilmoitusalueilla (alaraja–yläraja)"]);
  else if (last != null) keys.push([`${fmtHa(last)} ha`, "vahvistettua muutosta hankevyöhykkeellä vuodesta 2025"]);
  const lajit = new Set(alerts.flatMap((a) => (a.luontoarvot?.lajit || []).filter((l) => l.liite_iv || l.erityisesti_suojeltava).map((l) => l.laji)));
  if (lajit.size) keys.push([`${lajit.size} ${lajit.size === 1 ? "laji" : "lajia"}`, `liitteen IV tai erityisesti suojeltavia lajeja havaittu hälytysten alueella tai lähellä (${[...lajit].join(", ")})`]);
  if (permits.length) keys.push([`${permits.reduce((s, a) => s + (a.todisteet || []).length, 0)} lupaa`, "rakentamislupia tarkastelualueella (Ryhti)"]);
  return (
    <section className="keys" aria-label="Avainluvut">
      {keys.map(([v, l]) => <div key={l} className="key"><span className="v">{v}</span><span className="l">{l}</span></div>)}
    </section>
  );
}

export function Outline({ k, alerts }: { k: Kohde; alerts: Alert[] }) {
  const W = 600, H = 460;
  const f = frameFor([k.vyohyke, ...alerts.map((a) => a.geometria)], W, H - 24, 0.04);
  if (!f) return null;
  const paper = alerts.filter((a) => a.pinta_alan_lahde === "ilmoitettu" && a.tyyppi !== "lupasignaali");
  const sat = alerts.filter((a) => a.pinta_alan_lahde === "havaittu" && a.taso !== 4);
  const permits = alerts.filter((a) => a.tyyppi === "lupasignaali");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img">
      <title>Hankevyöhyke ja hälytysten rajaukset</title>
      {k.vyohyke && <path d={f.path(k.vyohyke)} className="zone" />}
      {paper.map((a) => <path key={a.id} d={f.path(a.geometria)} className="g-paper" fillRule="evenodd" />)}
      {sat.map((a) => <path key={a.id} d={f.path(a.geometria)} className="g-sat" fillRule="evenodd" />)}
      {permits.map((a) => <path key={a.id} d={f.path(a.geometria)} className="g-permit" />)}
      <ScaleBar km={scaleBarKm(f.s, W)} s={f.s} H={H} size={Math.max(9, W / 11)} />
    </svg>
  );
}

export function Picture({ img, alt, caption }: { img?: Img; alt: string; caption: string }) {
  return (
    <figure className="pic">
      {/* Valmiiksi pienennettyjä JPEG-kuvia (520 px), kuvaoptimointia ei tarvita */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      {img ? <img src={img.src} alt={alt} loading="lazy" /> : <div className="ph">Kuvaa ei ole</div>}
      <figcaption>{caption}</figcaption>
    </figure>
  );
}

const STOP_STATE: Record<string, [string, string]> = {
  muutosta: ["high", "Muutosta keskeytyksen jälkeen"],
  ei_nakyvaa_muutosta: ["calm", "Ei näkyvää muutosta"],
  epavarma: ["follow", "Epävarma: ei luotettavaa kuvaa"],
  ei_aineistoa: ["follow", "Ei vielä kuvia keskeytyksen jälkeen"],
};

export function StopSection({ o, imgs }: { o: Keskeytys; imgs: Record<string, Img> }) {
  const [cls, label] = STOP_STATE[o.tila] || ["follow", o.tila];
  const lajiGen = o.laji === "keskeytysmääräys" ? "keskeytysmääräyksen" : "keskeytyskehotuksen";
  const s2 = o.s2 || {}, s1 = o.s1 || {}, hk = s1.herkkyys;
  let s1text: string;
  if (!s1.ylilennot_jalkeen) s1text = "Sentinel-1-tutka: ei vielä ylilentoja keskeytyksen jälkeen.";
  else if (s1.vyohyke_ha == null) s1text = `Sentinel-1-tutka: ${s1.ylilennot_jalkeen} ylilentoa keskeytyksen jälkeen, vertailuun tarvitaan vähintään 3.`;
  else s1text = `Sentinel-1-tutka (${s1.ylilennot_jalkeen} ylilentoa ${fmtD(o.pvm)}–${fmtD(s1.viimeisin)}, ei riipu pilvistä): takaisinsironnan laskua ${fmtHa(s1.vyohyke_ha)} ha hankevyöhykkeen metsässä, ympäröivässä metsässä samaan alaan suhteutettuna ${fmtHa(s1.kontrolli_ha)} ha${s1.muutosta ? " – selvästi enemmän kuin ympäristössä." : "."}`;
  let hktext = "Tutkan herkkyyttä ei voitu testata: alueella ei ole aiempaa varmistettua raivausta lumettomalta ajalta.";
  if (hk) hktext = hk.riittava
    ? `Herkkyystesti: tutka näki ${Math.round(hk.havaittu_osuus * 100)} % vyöhykkeen aiemmasta raivauksesta (${fmtD(hk.jakso[0])}–${fmtD(hk.jakso[1])}, ${fmtHa(hk.raivattu_ha)} ha; ympäröivässä metsässä ${Math.round(hk.kontrolli_osuus * 100)} %). Tutka erottaa raivauksen tällä alueella, mutta näkee siitä vain osan.`
    : `Herkkyystesti: tutka näki vain ${Math.round(hk.havaittu_osuus * 100)} % vyöhykkeen aiemmasta raivauksesta (${fmtD(hk.jakso[0])}–${fmtD(hk.jakso[1])}, ${fmtHa(hk.raivattu_ha)} ha). Tällä alueella tutkatulos ei ole luotettava, eikä sitä käytetä johtopäätökseen.`;
  const rows = s2.kuvat || [];
  const pics = (["keskeytys_ennen", "keskeytys_jalkeen"] as const).filter((key) => imgs[key]);
  return (
    <section className="col" style={{ maxWidth: "none" }}>
      <h2>{lajiGen[0].toUpperCase() + lajiGen.slice(1)} jälkeen</h2>
      <div className="frame stop">
        <span className={`stopchip ${cls}`}>{label}</span>
        <p>{`${o.viranomainen} antoi ${fmtD(o.pvm)} ${lajiGen}${o.maaraaika ? ` (määräaika ${fmtD(o.maaraaika)})` : ""}. ${o.kuvaus || ""}`}</p>
        {o.lahde && <div className="links"><a href={o.lahde} target="_blank" rel="noopener">Lähde</a></div>}
        <p className="small">{`Hankevyöhykkeen metsää, joka oli vielä metsää keskeytyksen alkaessa, verrataan viimeisimpään selkeään kuvaan ennen keskeytystä (${s2.vertailukuva ? fmtD(s2.vertailukuva) : "ei kuvaa"}). Kasvillisuuden laskusta on vähennetty vuodenajan vaihtelu, ja tulosta verrataan ympäröivään metsään, jotta utu ja syksyn muutokset eivät näy raivauksena.`}</p>
        {rows.length ? (
          <div className="scroll">
            <table className="data">
              <thead><tr>{["Sentinel-2-kuva", "Lasku vyöhykkeellä", "Ympäröivä metsä", "Näkyvyys", "Tulkinta"].map((t) => <th key={t}>{t}</th>)}</tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.pvm}>
                    <td className="num">{fmtD(r.pvm)}</td><td className="num">{fmtHa(r.vyohyke_ha)} ha</td>
                    <td className="num">{fmtHa(r.kontrolli_ha)} ha</td><td className="num">{Math.round(r.peitto * 100)} %</td>
                    <td>{r.muutosta ? "muutosta" : r.luotettava ? "ei muutosta" : "ei luotettava (utu tai pilvet)"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="small">Sentinel-2: ei vielä selkeitä kuvia keskeytyksen jälkeen.</p>}
        <p>{s1text}</p>
        <p className="small">{hktext}</p>
        {pics.length > 0 && (
          <div className="pics">
            {pics.map((key) => <Picture key={key} img={imgs[key]} alt={`Sentinel-2 ${imgs[key].kuvaus}`} caption={`Sentinel-2 ${imgs[key].kuvaus}`} />)}
          </div>
        )}
        <p className="small">{`Kymmenen metrin tarkkuudella ei näe koneita, murskausta, ojitusta tai pieniä maansiirtoja, eikä kuvista näe, kuka muutoksen teki. Laskettu ${fmtD(o.laskettu)}.`}</p>
      </div>
    </section>
  );
}

const YVA_STATE: Record<string, [string, string]> = {
  paattynyt: ["calm", "YVA päättynyt"],
  ei_tarvita: ["calm", "YVA:ta ei sovelleta"],
  kaynnissa: ["follow", "YVA kesken"],
  ei_tietoa: ["follow", "YVA-tila ei tiedossa"],
};

/** YVA-menettelyn tila datakeskusrekisterin mukaan. Vain tosiasiat ja lähde: ei arviota laillisuudesta. */
export function YvaSection({ yva }: { yva: Yva[] }) {
  if (!yva.length) return null;
  return (
    <section className="col" style={{ maxWidth: "none" }}>
      <h2>YVA-menettely</h2>
      {yva.map((y, i) => {
        const [cls, label] = YVA_STATE[y.tila] || ["follow", y.tila];
        const v = y.viimeisin;
        return (
          <div key={y.rekisteri_url || i} className="frame stop">
            <span className={`stopchip ${cls}`}>{label}</span>
            {yva.length > 1 && y.hanke && <b>{y.hanke}</b>}
            <p>{y.teksti}{y.diaarinumero ? ` Diaarinumero ${y.diaarinumero}.` : ""}</p>
            {v?.kuvaus && <p className="small">{`Viimeisin YVA-merkintä${v.pvm ? ` ${fmtD(v.pvm)}` : ""}${v.viranomainen ? ` (${v.viranomainen})` : ""}: ${v.kuvaus}`}</p>}
            {y.ajoitus && <p>{y.ajoitus.teksti}</p>}
            <div className="links">
              {y.lahde_url && y.lahde_url !== y.rekisteri_url && <a href={y.lahde_url} target="_blank" rel="noopener">YVA-asiakirja (ymparisto.fi)</a>}
              {y.rekisteri_url && <a href={y.rekisteri_url} target="_blank" rel="noopener">Lähde: datakeskusrekisteri</a>}
            </div>
            <p className="small">{`Tila on päätelty automaattisesti Datakeskushankkeiden kansallisen rekisterin (CC BY 4.0) päätöskirjauksista${y.vaihe_vahvistettu ? "; hankkeen vaihe on rekisterin ylläpitäjän vahvistama" : ""}. Rekisteri on esiversio, joten tarkista tieto alkuperäisestä lähteestä. Työkalu ei arvioi, oliko jokin toimenpide sallittu: sen arvioi viranomainen.`}</p>
          </div>
        );
      })}
    </section>
  );
}
