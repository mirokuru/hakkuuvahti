// Luontoarvosignaali (src/hakkuuvahti/lajit.py, PLAN §14): laji.fi-havainnot hälytyksen alueella tai lähellä.
import { alertAnchor, fmtD, shortLevel } from "@/lib/fmt";
import type { Alert, Laji } from "@/lib/types";

const THREATENED = ["CR", "EN", "VU"];
const LAJI_FI = "https://laji.fi/";

export function asema(l: Laji): string {
  if (l.liite_iv) return "luontodirektiivin liite IV";
  if (l.erityisesti_suojeltava) return "erityisesti suojeltava";
  if (l.uhanalaisuus && THREATENED.includes(l.uhanalaisuus)) return `uhanalainen (${l.uhanalaisuus})`;
  return "rauhoitettu tai direktiivilaji";
}

/** Sijainnin tarkkuus on enintään 100 m: alle 10 m:n etäisyys luetaan alueelle. */
export const etaisyys = (m: number) => (m < 10 ? "alueella tai reunalla" : `${m} m päässä`);

const strong = (l: Laji) => l.liite_iv || l.erityisesti_suojeltava;

/** Hälytyskortin tiivis lista. */
export function LuontoarvoList({ a }: { a: Pick<Alert, "luontoarvot"> }) {
  const la = a.luontoarvot;
  if (!la || (!la.lajit.length && !la.elinymparistot.length)) return null;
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
        {!!la.elinymparistot.length && (
          <li>{`Elinympäristömerkintä metsänkäyttöilmoituksessa: ${[...new Set(la.elinymparistot.map((e) => e.ilmoitus))].join(", ")}`}</li>
        )}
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

export function LuontoarvoSection({ alerts }: { alerts: Alert[] }) {
  const rows = koonti(alerts);
  const habitats = alerts.flatMap((a) => (a.luontoarvot?.elinymparistot || []).map((e) => ({ ...e, a })));
  if (!rows.length && !habitats.length) return null;
  const dist = alerts.find((a) => a.luontoarvot)?.luontoarvot?.etaisyys_m ?? 50;
  const iv = rows.some((r) => r.liite_iv);
  return (
    <section className="col" style={{ maxWidth: "none" }} id="luontoarvot">
      <h2>Luontoarvot</h2>
      <p className="small" style={{ maxWidth: "46rem" }}>
        {`Laji.fi:n julkiset havainnot suojelun kannalta merkittävistä lajeista hälytysten alueella tai enintään ${dist} m:n päässä (vuodesta 2010, sijainnin tarkkuus enintään 100 m). `}
        {iv && "Luontodirektiivin liitteen IV lajien lisääntymis- ja levähdyspaikkojen hävittäminen ja heikentäminen on kielletty (luonnonsuojelulaki 78 §) pinta-alasta riippumatta. "}
        Havainto ei yksin osoita lisääntymis- tai levähdyspaikkaa. Havainnon puuttuminen ei kerro mitään: herkkien lajien sijainnit on karkeistettu, eikä kaikkia selvityksiä ole viety laji.fi:hin.
      </p>
      <div className="frame">
        {!!rows.length && (
          <div className="scroll">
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
        {!!habitats.length && (
          <p className="small">{`Metsänkäyttöilmoituksissa on hälytysten alueella elinympäristömerkintä (ilmoitukset ${[...new Set(habitats.map((h) => h.ilmoitus))].join(", ")}). Merkinnän tarkka merkitys on vielä tulkitsematta.`}</p>
        )}
      </div>
      <p className="next" style={{ maxWidth: "46rem" }}><b>Jatkotoimi: </b>Pyydä hankkeen YVA-selostuksen tai kaavan luontoselvitys ja kysy ELY-keskukselta tai Lupa- ja valvontavirastolta, onko lajin lisääntymis- tai levähdyspaikka rajattu. Havaintojen lähde: <a href={LAJI_FI} target="_blank" rel="noopener">Lajitietokeskus, laji.fi</a>.</p>
    </section>
  );
}
