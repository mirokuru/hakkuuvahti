// Luontoarvosignaali (src/hakkuuvahti/lajit.py, PLAN §14): laji.fi-havainnot hälytyksen alueella tai lähellä.
import { alertAnchor, fmtD, fmtHa, shortLevel } from "@/lib/fmt";
import type { Alert, Laji, Luontokohde, Pienvesi } from "@/lib/types";

const THREATENED = ["CR", "EN", "VU"];
const LAJI_FI = "https://laji.fi/";

export function asema(l: Laji): string {
  if (l.liite_iv) return "luontodirektiivin liite IV";
  if (l.erityisesti_suojeltava) return "erityisesti suojeltava";
  if (l.uhanalaisuus && THREATENED.includes(l.uhanalaisuus)) return `uhanalainen (${l.uhanalaisuus})`;
  return "rauhoitettu tai direktiivilaji";
}

export const kohdeNimi = (e: Luontokohde) => e.elinymparisto || e.luontokohde || "luontokohde";
/** Ilmoitus tai Metsäkeskuksen rekisteri (rekisterikohteelle sen alueen ilmoitukset). */
export function kohdeLahde(e: Luontokohde): string {
  if (e.rekisteri) return `Metsäkeskuksen rekisteri${e.ilmoitukset?.length ? `; alueella ilmoitus ${e.ilmoitukset.join(", ")}` : "; alueella ei ilmoitusta"}`;
  return `${e.ilmoitus}${e.rekisterissa ? " (myös rekisterissä)" : ""}`;
}
export function kohdeTyyppi(e: Luontokohde): string {
  const t = [e.metsalaki_10 ? "metsälain 10 §:n erityisen tärkeä elinympäristö" : "muu luontokohde"];
  if (e.elinymparisto && e.luontokohde) t.push(`lisäksi ${e.luontokohde.startsWith("Natura") ? e.luontokohde : e.luontokohde.toLowerCase()}`);
  if (e.vesilaki) t.push("vesilaki 2:11 § voi soveltua");
  return t.join("; ");
}

/** Säilyikö kuvio: vahvistettu metsänpeitteen muutos kuvion metsäpikseleillä. */
export function sailyminen(e: Luontokohde): string {
  const s = e.sailyminen;
  if (!s) return "";
  if (s.tila === "ei_arvioitavissa") return `ei arvioitavissa: ${s.syy}`;
  const osa = s.arvioitu_ha != null && e.ha && s.arvioitu_ha < 0.9 * e.ha ? ` (arvioitu ${fmtHa(s.arvioitu_ha)} ha:n osalta)` : "";
  if (s.tila === "ei_muutosta") return `ei vahvistettua muutosta${osa}`;
  const pct = Math.round((s.muuttunut_osuus ?? 0) * 100);
  const ennen = (s.ennen_ilmoitusta_osuus ?? 0) >= 0.5 ? ", enimmäkseen ennen ilmoitusta" : "";
  const puuton = s.puuton_osuus != null ? `; puuton ${Math.round(s.puuton_osuus * 100)} % (${fmtD(s.puuton_pvm)})` : "";
  return `${s.tila === "muuttunut" ? "muuttunut" : "osittain muuttunut"}: ${pct} % metsäpikseleistä${osa}, ensimmäinen vahvistus ${fmtD(s.ensimmainen)}${ennen}${puuton}`;
}

/** Sijainnin tarkkuus on enintään 100 m: alle 10 m:n etäisyys luetaan alueelle. */
export const etaisyys = (m: number) => (m < 10 ? "alueella tai reunalla" : `${m} m päässä`);

const strong = (l: Laji) => l.liite_iv || l.erityisesti_suojeltava;

export const pvNimi = (p: Pienvesi) => (p.tyyppi === "virtavesi" ? "2–5 m:n virtavesi" : p.tyyppi);
const pvVahva = (p: Pienvesi) => p.tyyppi === "lähde" || ((p.luokka ?? 0) >= 4 && p.tarkkuus !== "epätarkka");
/** Purohelmi-mallin ennuste tai maastotietokannan kohde. */
export function pvArvio(p: Pienvesi): string {
  if (p.tyyppi === "puro") return `ennustettu luonnontila: ${p.luonnontila} (${p.tarkkuus} ennuste, valuma-alue ${p.valuma_km2} km²)`;
  if (p.tyyppi === "lähde") return "maastotietokannan lähde";
  return `${p.kpl} uomajaksoa; voi olla puro tai kaivettu valtaoja`;
}
const VESILAKI = "Luonnontilaisen noron, lähteen (ei Lapin maakunnassa) ja enintään hehtaarin lammen (ei Lapin maakunnassa) luonnontilan vaarantaminen on kielletty (vesilaki 2 luku 11 §).";

/** Hälytyskortin tiivis lista. */
export function LuontoarvoList({ a }: { a: Pick<Alert, "luontoarvot"> }) {
  const la = a.luontoarvot;
  const pv = la?.pienvedet || [];
  if (!la || (!la.lajit.length && !la.elinymparistot.length && !pv.length)) return null;
  return (
    <div className="luonto">
      <b>Luontoarvot (alueella tai ≤ {la.etaisyys_m} m):</b>
      <ul>
        {la.lajit.map((l) => (
          <li key={l.taksoni} className={strong(l) ? "strong" : undefined}>
            <a href={l.url} target="_blank" rel="noopener">{l.laji}</a>
            {` – ${asema(l)}, ${etaisyys(l.etaisyys_m)}, ${l.havaintoja} havaintoa, viimeksi ${fmtD(l.viimeisin) || "ei päivää"}`}
          </li>
        ))}
        {la.elinymparistot.map((e, i) => (
          <li key={`${e.ilmoitus}-${i}`} className={e.korottava ? "strong" : undefined}>
            <b>{kohdeNimi(e)}</b>{` – ${kohdeTyyppi(e)}, ${e.rekisteri ? "" : "ilmoitus "}${kohdeLahde(e)}, kuvio ${fmtHa(e.ha)} ha`}
            {e.sailyminen && e.sailyminen.tila !== "ei_arvioitavissa" && `. Kuvio: ${sailyminen(e)}`}
          </li>
        ))}
        {pv.map((p) => (
          <li key={p.tunniste} className={pvVahva(p) ? "strong" : undefined}>
            <b>{pvNimi(p)}</b>{` – ${pvArvio(p)}, ${etaisyys(p.etaisyys_m)}`}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Saman tason hälytykset erotetaan: tasolla 4 lähde (ilmoitettu / havaittu), muilla päivä. */
const tunnus = (a: Alert) => `${shortLevel(a)} ${a.taso === 4 ? a.pinta_alan_lahde : fmtD(a.tapahtuma_pvm)}`;

type Rivi = Laji & { halytykset: Alert[] };

/** Alueen kaikkien hälytysten lajit yhteen: lyhin etäisyys, eniten havaintoja, viimeisin päivä. */
export function koonti(alerts: Alert[]): Rivi[] {
  const m = new Map<string, Rivi>();
  for (const a of alerts) {
    for (const l of a.luontoarvot?.lajit || []) {
      const r = m.get(l.taksoni);
      if (!r) { m.set(l.taksoni, { ...l, halytykset: [a] }); continue; }
      r.etaisyys_m = Math.min(r.etaisyys_m, l.etaisyys_m);
      r.havaintoja = Math.max(r.havaintoja, l.havaintoja);
      if ((l.viimeisin || "") > (r.viimeisin || "")) r.viimeisin = l.viimeisin;
      r.halytykset.push(a);
    }
  }
  return [...m.values()].sort((x, y) =>
    Number(strong(y)) - Number(strong(x)) || Number(y.liite_iv) - Number(x.liite_iv) || x.etaisyys_m - y.etaisyys_m);
}

type PvRivi = Pienvesi & { halytykset: Alert[] };

/** Sama lähde tai uomajakso voi olla usean hälytyksen lähellä: yksi rivi, lyhin etäisyys. */
function pvKoonti(alerts: Alert[]): PvRivi[] {
  const m = new Map<string, PvRivi>();
  for (const a of alerts) {
    for (const p of a.luontoarvot?.pienvedet || []) {
      const r = m.get(p.tunniste);
      if (!r) { m.set(p.tunniste, { ...p, halytykset: [a] }); continue; }
      r.etaisyys_m = Math.min(r.etaisyys_m, p.etaisyys_m);
      r.kpl = Math.max(r.kpl ?? 0, p.kpl ?? 0) || undefined;
      if (!r.halytykset.includes(a)) r.halytykset.push(a);
    }
  }
  return [...m.values()].sort((x, y) => Number(pvVahva(y)) - Number(pvVahva(x)) || (y.luokka ?? 0) - (x.luokka ?? 0) || x.etaisyys_m - y.etaisyys_m);
}

type KohdeRivi = Luontokohde & { avain: string; halytykset: Alert[] };

/** Sama ilmoituskuvio voi osua useaan hälytykseen: yksi rivi per ilmoitus, kohde ja ala. */
function kohdeKoonti(alerts: Alert[]): KohdeRivi[] {
  const m = new Map<string, KohdeRivi>();
  for (const a of alerts) {
    for (const e of a.luontoarvot?.elinymparistot || []) {
      const avain = e.rekisteri ? `R${e.tunniste}` : `${e.ilmoitus}|${kohdeNimi(e)}|${e.ha}`;
      const r = m.get(avain);
      if (r) { if (!r.halytykset.includes(a)) r.halytykset.push(a); } else m.set(avain, { ...e, avain, halytykset: [a] });
    }
  }
  return [...m.values()].sort((x, y) => Number(y.korottava) - Number(x.korottava) || Number(y.metsalaki_10) - Number(x.metsalaki_10));
}

export function LuontoarvoSection({ alerts }: { alerts: Alert[] }) {
  const rows = koonti(alerts);
  const kohteet = kohdeKoonti(alerts);
  const pv = pvKoonti(alerts);
  if (!rows.length && !kohteet.length && !pv.length) return null;
  const dist = alerts.find((a) => a.luontoarvot)?.luontoarvot?.etaisyys_m ?? 50;
  const iv = rows.some((r) => r.liite_iv);
  return (
    <section className="col" style={{ maxWidth: "none" }} id="luontoarvot">
      <h2>Luontoarvot</h2>
      {!!rows.length && <p className="small" style={{ maxWidth: "46rem" }}>
        {`Laji.fi:n julkiset havainnot suojelun kannalta merkittävistä lajeista hälytysten alueella tai enintään ${dist} m:n päässä (vuodesta 2010, sijainnin tarkkuus enintään 100 m). `}
        {iv && "Luontodirektiivin liitteen IV lajien lisääntymis- ja levähdyspaikkojen hävittäminen ja heikentäminen on kielletty (luonnonsuojelulaki 78 §) pinta-alasta riippumatta. "}
        Havainto ei yksin osoita lisääntymis- tai levähdyspaikkaa. Havainnon puuttuminen ei kerro mitään: herkkien lajien sijainnit on karkeistettu, eikä kaikkia selvityksiä ole viety laji.fi:hin.
      </p>}
      {!rows.length && <p className="small" style={{ maxWidth: "46rem" }}>Hälytysten alueen luontokohteet ja pienvedet. Laji.fi:ssä ei ole julkisia havaintoja suojelun kannalta merkittävistä lajeista {dist} m:n etäisyydellä, mikä ei kerro lajien puuttumisesta.</p>}
      <div className="frame">
        {!!rows.length && (
          <div className="scroll">
            {!!(kohteet.length || pv.length) && <h3 className="luonto-h">Lajihavainnot (laji.fi)</h3>}
            <table className="data">
              <thead><tr>{["Laji", "Asema", "Lähin", "Havaintoja", "Viimeisin", "Hälytykset"].map((t) => <th key={t}>{t}</th>)}</tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.taksoni}>
                    <td><a href={r.url} target="_blank" rel="noopener">{r.laji}</a> <i className="sci">{r.tieteellinen}</i></td>
                    <td>{asema(r)}</td>
                    <td>{etaisyys(r.etaisyys_m)}</td>
                    <td className="num">{r.havaintoja}</td>
                    <td className="num">{fmtD(r.viimeisin)}</td>
                    <td>{r.halytykset.map((a, i) => (
                      <span key={a.id}>{i > 0 && ", "}<a href={`#${alertAnchor(a.id)}`} title={a.otsikko}>{tunnus(a)}</a></span>
                    ))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!!kohteet.length && (
          <div className="scroll">
            <h3 className="luonto-h">Kirjatut luontokohteet (metsänkäyttöilmoitukset ja Metsäkeskuksen rekisteri)</h3>
            <table className="data">
              <thead><tr>{["Kohde", "Merkintä", "Lähde", "Kuvio", "Säilyminen", "Hälytykset"].map((t) => <th key={t}>{t}</th>)}</tr></thead>
              <tbody>
                {kohteet.map((r) => (
                  <tr key={r.avain}>
                    <td>{r.korottava ? <b>{kohdeNimi(r)}</b> : kohdeNimi(r)}</td>
                    <td>{kohdeTyyppi(r)}{r.hakkuutapa ? `; ilmoitettu hakkuutapa: ${r.hakkuutapa.toLowerCase()}` : ""}{r.toimenpide ? `; toimenpide: ${r.toimenpide.toLowerCase()}` : ""}</td>
                    <td>{kohdeLahde(r)}</td>
                    <td className="num">{fmtHa(r.ha)} ha</td>
                    <td className={r.sailyminen?.tila === "muuttunut" ? "warn" : undefined}>{sailyminen(r)}</td>
                    <td>{r.halytykset.map((a, i) => (
                      <span key={a.id}>{i > 0 && ", "}<a href={`#${alertAnchor(a.id)}`} title={a.otsikko}>{tunnus(a)}</a></span>
                    ))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="small">Kirjaus tarkoittaa, että ilmoittaja tai Metsäkeskus on tunnistanut kohteen. Metsäkeskuksen rekisteri (erityisen tärkeät elinympäristökuviot) on kerätty pääosin 1998–2011, uudet kohteet varmennetaan maastossa; rekisteristä puuttuu suuri osa kohteista. Säilyminen: vahvistettu metsänpeitteen muutos (Sentinel-2 ja -1, oma muutostunnistus) kuvion metsäpikseleillä tarkastelujakson aikana. Muuttunut = vähintään puolet, osittain = 15–50 %; pienellä kuviolla osa voi olla naapurikuvion hakkuun reunaa, ja varovainen poimintahakkuu jää usein havaitsematta. Puuton = osuus kuvion metsäpikseleistä, joiden NDVI on uusimmassa selkeässä Sentinel-2-kuvassa alle muuttumattoman metsän tavallisen vaihtelun; avohakkuun jälkeen se on yleensä yli puolet, harvennuksen jälkeen lähes nolla. Ilmoitettu hakkuutapa kertoo, mitä kuviolle on aiottu.{kohteet.some((r) => r.vesilaki) && ` ${VESILAKI}`} Koodisto: Suomen metsäkeskus.</p>
          </div>
        )}
        {!!pv.length && (
          <div className="scroll">
            <h3 className="luonto-h">Pienvedet</h3>
            <table className="data">
              <thead><tr>{["Kohde", "Arvio", "Lähin", "Aineisto", "Hälytykset"].map((t) => <th key={t}>{t}</th>)}</tr></thead>
              <tbody>
                {pv.map((r) => (
                  <tr key={r.tunniste}>
                    <td>{pvVahva(r) ? <b>{pvNimi(r)}</b> : pvNimi(r)}</td>
                    <td>{pvArvio(r)}</td>
                    <td>{etaisyys(r.etaisyys_m)}</td>
                    <td>{r.lahde}</td>
                    <td>{r.halytykset.map((a, i) => (
                      <span key={a.id}>{i > 0 && ", "}<a href={`#${alertAnchor(a.id)}`} title={a.otsikko}>{tunnus(a)}</a></span>
                    ))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="small">Lähteet ja 2–5 m:n virtavedet: Maanmittauslaitoksen maastotietokanta. Purojen ennustettu luonnontila: SYKE:n PUROHELMI-malli (luokat 1 suojeluarvo vähäinen … 5 täysin luonnontilainen); se on mallin arvio, ei maastotarkistus. Alle 2 m:n uomia ei näytetä, koska kartta-aineisto ei erota luonnonuomaa kaivetusta ojasta, ja norot puuttuvat siitä lähes kokonaan: pienvesien puuttuminen listalta ei kerro, ettei niitä ole. Lähteen, puron ja noron välitön lähiympäristö on metsälain 10 §:n erityisen tärkeä elinympäristö, jos se on luonnontilainen tai sen kaltainen. {VESILAKI}</p>
          </div>
        )}
      </div>
      <p className="next" style={{ maxWidth: "46rem" }}><b>Jatkotoimi: </b>
        {!!rows.length && "Pyydä hankkeen YVA-selostuksen tai kaavan luontoselvitys ja kysy ELY-keskukselta tai Lupa- ja valvontavirastolta, onko lajin lisääntymis- tai levähdyspaikka rajattu. "}
        {!!kohteet.length && "Tarkista ennen–jälkeen-kuvista, onko kirjattu kuvio säilynyt, ja pyydä tarvittaessa Metsäkeskukselta tieto ilmoituksen käsittelystä. "}
        {pv.some(pvVahva) && "Kysy ELY-keskukselta, onko lähteen tai puron luonnontila arvioitu ja onko hankkeen luontoselvityksessä huomioitu pienvedet. "}
        {!!rows.length && <>Havaintojen lähde: <a href={LAJI_FI} target="_blank" rel="noopener">Lajitietokeskus, laji.fi</a>.</>}
      </p>
    </section>
  );
}
