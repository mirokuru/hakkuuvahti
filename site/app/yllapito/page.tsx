import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { kayttaja } from "@/lib/auth";
import { db } from "@/lib/db";
import { alertAnchor, fmtD, sitePath } from "@/lib/fmt";
import { ROOLIT } from "@/lib/tilat-yhteiset";
import { KasiteltyValinta, RooliValinta } from "./Valinnat";

export const metadata: Metadata = { title: "Ylläpito" };

export default function Page() {
  return (
    <div className="wrap admin">
      <Link href="/" className="back">← Kaikki hälytykset</Link>
      <h1>Ylläpito</h1>
      <Suspense fallback={<p className="small">Ladataan…</p>}>
        <Yllapito />
      </Suspense>
    </div>
  );
}

type PalauteRivi = { id: string; halytys: string | null; alue: string | null; teksti: string; luotu: Date; kasitelty: boolean; nimi: string | null; email: string | null };
type KayttajaRivi = { id: string; name: string; email: string; rooli: string; createdAt: Date };

async function Yllapito() {
  const u = await kayttaja();
  if (!u) return <p>Kirjaudu sisään Google-tilillä (oikea yläkulma).</p>;
  if (u.rooli !== "yllapitaja") return <p>Tämä sivu on vain ylläpitäjille.</p>;
  const [palaute, kayttajat] = await Promise.all([
    db().query<PalauteRivi>(`select p.id, p.halytys, p.alue, p.teksti, p.luotu, p.kasitelty, u.name nimi, u.email
      from palaute p left join "user" u on u.id = p.kayttaja order by p.kasitelty, p.luotu desc limit 500`),
    db().query<KayttajaRivi>(`select id, name, email, rooli, "createdAt" from "user" order by "createdAt"`),
  ]);
  const avoimia = palaute.rows.filter((p) => !p.kasitelty).length;
  return (
    <>
      <section className="col" style={{ maxWidth: "none" }}>
        <h2>Palaute ({avoimia} käsittelemättä)</h2>
        {!palaute.rows.length ? <p className="small">Palautetta ei vielä ole.</p> : (
          <table>
            <thead><tr><th>Saapunut</th><th>Kohde</th><th>Palaute</th><th>Lähettäjä</th><th>Käsitelty</th></tr></thead>
            <tbody>
              {palaute.rows.map((p) => (
                <tr key={p.id} className={p.kasitelty ? "done" : undefined}>
                  <td>{fmtD(p.luotu.toISOString())}</td>
                  <td>{p.alue ? <Link href={sitePath(p.alue) + (p.halytys ? `#${alertAnchor(p.halytys)}` : "")}>{p.halytys ? "hälytys" : "kohde"}: {p.alue}</Link> : "palvelu"}</td>
                  <td className="teksti">{p.teksti}</td>
                  <td>{p.nimi}<br /><a href={`mailto:${p.email}`}>{p.email}</a></td>
                  <td><KasiteltyValinta id={Number(p.id)} value={p.kasitelty} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section className="col" style={{ maxWidth: "none", marginTop: 32 }}>
        <h2>Käyttäjät ({kayttajat.rows.length})</h2>
        <p className="small">Muokkaaja voi merkitä hälytysten käsittelytilan. Ylläpitäjä näkee lisäksi palautteen ja voi antaa rooleja.</p>
        <table>
          <thead><tr><th>Nimi</th><th>Sähköposti</th><th>Kirjautui ensin</th><th>Rooli</th></tr></thead>
          <tbody>
            {kayttajat.rows.map((k) => (
              <tr key={k.id}>
                <td>{k.name}</td><td>{k.email}</td><td>{fmtD(k.createdAt.toISOString())}</td>
                <td><RooliValinta id={k.id} value={k.rooli} roolit={ROOLIT} itse={k.id === u.id} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
