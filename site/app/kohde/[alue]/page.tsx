import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { AlertCard } from "@/components/AlertCard";
import { LuontoarvoSection } from "@/components/Luontoarvot";
import { Palaute } from "@/components/Palaute";
import { Chart } from "@/components/Chart";
import { Situation } from "@/components/Situation";
import { type Img, KeyFigures, Outline, Picture, StopSection, YvaSection } from "@/components/SiteParts";
import { Timeline } from "@/components/Timeline";
import { getAlerts, getKohde, getKohteet, imageUrl } from "@/lib/data";
import { fmtD, fmtHa, hanke, isHigh, karttapaikka, sortAlerts, toCard } from "@/lib/fmt";
import { getTilat } from "@/lib/tilat";
import type { Kohde } from "@/lib/types";

export async function generateStaticParams() {
  const [kohteet, alerts] = await Promise.all([getKohteet(), getAlerts()]);
  const alueet = [...new Set([...kohteet.map((k) => k.alue), ...alerts.map((a) => a.alue)])];
  // Cache Components vaatii vähintään yhden reitin; tyhjällä aineistolla varareitti näyttää "ei löytynyt"
  return (alueet.length ? alueet : ["_"]).map((alue) => ({ alue }));
}

async function load(alue: string) {
  const [k, all] = await Promise.all([getKohde(alue), getAlerts()]);
  const alerts = sortAlerts(all.filter((a) => a.alue === alue));
  return { k, alerts };
}

export async function generateMetadata({ params }: PageProps<"/kohde/[alue]">): Promise<Metadata> {
  const { alue } = await params;
  const { k, alerts } = await load(alue);
  return { title: k?.nimi || (alerts[0] && hanke(alerts[0])?.nimi) || alue };
}

/** Lukutarkistus Syken Tarkkaan: Tarkka ei tue linkkiä sijaintiin ja päivään, joten annetaan ne tekstinä. */
function tarkkaText(k: Kohde): string | null {
  const kp = k.keskipiste;
  if (!kp) return null;
  const c = (v: number) => v.toLocaleString("fi-FI", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
  const j = k.kuvat?.jalkeen?.kuvaus || "";
  const pvm = /^\d{1,2}\.\d{1,2}\.\d{4}$/.test(j) ? j : null;
  return ` näyttää samat Sentinel-2-kuvat Suomen ympäristökeskuksen ylläpitämänä. Siirry kohtaan ${c(kp[0])}° N, ${c(kp[1])}° E${pvm ? ` ja valitse päivä ${pvm}` : ""}. Pilvettömiä kuvia on vain osalta päivistä.`;
}

export default async function SitePage({ params }: PageProps<"/kohde/[alue]">) {
  const { alue } = await params;
  const [{ k: kohde, alerts }, tilat] = await Promise.all([load(alue), getTilat()]);
  if (!kohde && !alerts.length) notFound();
  const k: Kohde = kohde ?? { alue };
  const h = alerts.length ? hanke(alerts[0]) : null;
  const name = k.nimi || h?.nimi || alue;
  const imgs: Record<string, Img> = Object.fromEntries(
    Object.entries(k.kuvat || {}).map(([key, v]) => [key, { src: imageUrl(v.tiedosto), kuvaus: v.kuvaus }]));
  const kp = karttapaikka(k.keskipiste_km || alerts[0]?.keskipiste_km, 8);
  const high = alerts.filter(isHigh).length;
  const cards = alerts.map(toCard);
  // Viestipohjat tarvitsevat kohteesta vain tunnistetiedot (ei aikasarjoja selaimeen)
  const paikka: Kohde = { alue: k.alue, nimi: k.nimi, kunta: k.kunta, keskipiste_km: k.keskipiste_km, rekisteri_url: k.rekisteri_url };
  const vaihe = k.vaihe || h?.vaihe_teksti;
  const rekisteri = k.rekisteri_url || h?.rekisteri_url;
  const tk = tarkkaText(k);
  const sr = k.sarja;
  const now = k.viety || k.laskettu || alerts[0]?.viety || "2026-01-01";
  return (
    <div className="wrap">
      <div className="site">
        <header className="col">
          <Link href="/" className="back">← Kaikki hälytykset</Link>
          <div className="eyebrow">{[k.kunta || h?.kunta, vaihe ? `vaihe: ${vaihe}` : null, k.vyohyke_ha ? `hankevyöhyke ${fmtHa(k.vyohyke_ha)} ha` : null].filter(Boolean).join(" · ")}</div>
          <h1>{name}</h1>
          <p className="lead">{alerts.length ? `${alerts.length} voimassa olevaa hälytystä, joista ${high} korkealla prioriteetilla.` : "Ei voimassa olevia hälytyksiä."} Aikajana näyttää, milloin kukin hälytys olisi syntynyt, jos työkalu olisi ajettu kahden viikon välein vuoden 2025 alusta.</p>
          <div className="links">
            {kp && <a href={kp} target="_blank" rel="noopener">Näytä kartalla (MML Karttapaikka)</a>}
            {rekisteri && <a href={rekisteri} target="_blank" rel="noopener">Hanke datakeskusrekisterissä</a>}
            <Palaute alue={alue} label="Anna palautetta kohteesta" />
          </div>
          <p className="small">Laskettu {fmtD(k.laskettu)}. Kyse on havainnoista ja vihjeistä. Toimenpiteiden laillisuuden arvioi viranomainen.</p>
        </header>

        <KeyFigures k={k} alerts={alerts} />

        {!!k.yva?.length && <YvaSection yva={k.yva} />}

        <LuontoarvoSection alerts={alerts} />

        {(k.keskeytykset || []).map((o) => <StopSection key={o.pvm} o={o} imgs={imgs} />)}

        {!!k.tilanteet?.length && (
          <section className="col" style={{ maxWidth: "none" }}>
            <h2>Havaitut tilanteet ja yhteydenotot ({k.tilanteet.length})</h2>
            <p className="small" style={{ maxWidth: "46rem" }}>Tilanne kokoaa havainnot, joiden perusteella on syytä pyytää asiakirjoja tai viranomaisen arviota. Se ei ole väite rikkomuksesta. Viestipohjat ovat luonnoksia: tarkista ja täydennä ne ja lähetä omalla nimelläsi.</p>
            <div className="cards">{k.tilanteet.map((t) => <Situation key={t.id} t={t} k={paikka} alerts={cards} />)}</div>
          </section>
        )}

        {!!k.aikajana?.length && (
          <section className="col" style={{ maxWidth: "none" }}>
            <h2>Aikajana</h2>
            <p className="small" style={{ maxWidth: "46rem" }}>Ylemmällä raidalla ovat ilmoituksiin ja lupiin perustuvat hälytykset, alemmalla satelliittihavaintoihin perustuvat. Vie osoitin merkin päälle nähdäksesi hälytyksen.</p>
            <div className="frame">
              <div className="legend" aria-hidden="true">
                <span><i className="key-dia" style={{ background: "var(--high)" }} />korkea prioriteetti</span>
                <span><i className="key-dia" style={{ background: "var(--follow)" }} />seuranta</span>
              </div>
              <div className="scroll"><Timeline events={k.aikajana} now={now} /></div>
            </div>
          </section>
        )}

        {sr && (
          <section className="col" style={{ maxWidth: "none" }}>
            <h2>Vahvistettu muutos kertyy</h2>
            <p className="small" style={{ maxWidth: "46rem" }}>{`Satelliittiaikasarjasta vahvistettu metsänpeitteen muutos hankevyöhykkeellä (${fmtHa(sr.vyohyke_metsaa_ha)} ha metsää). Kontrollimetsä on vyöhykkeen ulkopuolista metsää (${fmtHa(sr.kontrollimetsaa_ha)} ha), skaalattuna vyöhykkeen metsäalaan: se näyttää, paljonko muutosta tavallinen metsätalous tuottaisi samankokoisella alueella.`}</p>
            <div className="frame">
              <div className="legend" aria-hidden="true">
                <span><i className="key-line" style={{ background: "var(--s1)" }} />hankevyöhyke</span>
                <span><i className="key-line" style={{ background: "var(--s2)" }} />hankevyöhyke, herkkä vahvistus</span>
                <span><i className="key-line" style={{ background: "var(--s3)" }} />kontrollimetsä, skaalattu</span>
              </div>
              <div className="scroll"><Chart sr={sr} /></div>
              <details>
                <summary>Näytä luvut taulukkona</summary>
                <div className="scroll">
                  <table className="data">
                    <thead><tr>{["Viikko", "Vyöhyke (ha)", "Herkkä (ha)", "Kontrolli (ha)"].map((t) => <th key={t}>{t}</th>)}</tr></thead>
                    <tbody>
                      {sr.viikot.map((d, i) => (i % 4 === 0 || i === sr.viikot.length - 1) && (
                        <tr key={d}>{[fmtD(d), fmtHa(sr.vyohyke[i]), fmtHa(sr.vyohyke_herkka[i]), fmtHa(sr.kontrolli_skaalattu[i])].map((v, j) => <td key={j} className="num">{v}</td>)}</tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </div>
          </section>
        )}

        {(imgs.ennen || imgs.jalkeen) && (
          <section className="col" style={{ maxWidth: "none" }}>
            <h2>Ennen ja jälkeen</h2>
            <p className="small" style={{ maxWidth: "46rem" }}>Sentinel-2-kuvat hankevyöhykkeen ympäriltä (10 m:n pikselit). Ensimmäinen on muutosta edeltäneen kesän mediaani, toinen uusin selkeä kuva.</p>
            <div className="frame">
              <div className="pics">
                {([["ennen", "Ennen"], ["jalkeen", "Jälkeen"]] as const).filter(([key]) => imgs[key]).map(([key, lab]) => (
                  <Picture key={key} img={imgs[key]} alt={`${lab}: ${imgs[key].kuvaus}`} caption={`${lab}: ${imgs[key].kuvaus}`} />
                ))}
              </div>
            </div>
            {tk && <p className="small" style={{ maxWidth: "46rem" }}>Tarkista itse: <a href="https://tarkka.syke.fi/" target="_blank" rel="noopener">Syken Tarkka</a>{tk}</p>}
          </section>
        )}

        <section className="col" style={{ maxWidth: "none" }}>
          <h2>Rajaukset ja muutoskartta</h2>
          <div className="frame">
            <div className="pics">
              <figure className="pic outline">
                <Outline k={k} alerts={alerts} />
                <figcaption>Katkoviiva: hankevyöhyke. <span style={{ color: "var(--s1)" }}>Sininen</span>: ilmoitettu maankäyttömuodon muutos. <span style={{ color: "var(--s2)" }}>Oranssi</span>: havaittu muutos. Musta: rakentamislupien kohdat.</figcaption>
              </figure>
              {imgs.muutoskartta && <Picture img={imgs.muutoskartta} alt={imgs.muutoskartta.kuvaus} caption={`${imgs.muutoskartta.kuvaus}. Keltainen = tuorein, violetti = vanhin.`} />}
            </div>
          </div>
        </section>

        <section className="col" style={{ maxWidth: "none" }}>
          <h2>Hälytykset ({alerts.length})</h2>
          <div className="cards">{cards.map((a) => <AlertCard key={a.id} a={a} inSite tila={tilat[a.id]} />)}</div>
        </section>
      </div>
    </div>
  );
}
