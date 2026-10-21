import Link from "next/link";
import { alertAnchor, areaText, fmtD, hanke, isHigh, karttapaikka, levelName, sitePath, TAG } from "@/lib/fmt";
import type { Tila } from "@/lib/tilat-yhteiset";
import type { CardAlert } from "@/lib/types";
import { LuontoarvoList } from "./Luontoarvot";
import { Palaute } from "./Palaute";
import { StatusBox } from "./StatusBox";
import { Thumb } from "./Thumb";

const METSAKESKUS_URL = "https://www.metsakeskus.fi/fi/avoin-metsa-ja-luontotieto/aineistot-paikkatieto-ohjelmille/paikkatietoaineistot";

export function AlertCard({ a, inSite, tila }: { a: CardAlert; inSite: boolean; tila?: Tila }) {
  const high = isHigh(a);
  const h = hanke(a);
  const ev = a.todisteet || [];
  const kp = karttapaikka(a.keskipiste_km);
  const area = areaText(a);
  return (
    <article className="alert" id={alertAnchor(a.id)}>
      <div className="a-main">
        <div className="a-top">
          <span className={`prio ${high ? "high" : "follow"}`}>{high ? "Korkea" : "Seuranta"}</span>
          <span className="eyebrow">{`${levelName(a)} · ${fmtD(a.tapahtuma_pvm)}`}</span>
        </div>
        <h3 className="a-title">{a.otsikko}</h3>
        <div className="meta">
          {!inSite && <span><Link href={sitePath(a.alue)}>{h ? h.nimi : a.alue}</Link>{h?.kunta ? `, ${h.kunta}` : ""}</span>}
          {!inSite && h?.vaihe_teksti && <span>Vaihe: {h.vaihe_teksti}</span>}
          {area && <span className="area">{area}</span>}
          {a.tyokalu_nki_ensin && <span>Työkalu näki {fmtD(a.tyokalu_nki_ensin)}</span>}
        </div>
        {!!a.korotukset?.length && (
          <div className="chips">{a.korotukset.map((k) => <span key={k} className="chip">{TAG[k] || k.replaceAll("_", " ")}</span>)}</div>
        )}
        <p className="a-text">{a.kuvaus}</p>
        <LuontoarvoList a={a} />
        <p className="next"><b>Jatkotoimi: </b>{a.jatkotoimi}</p>
        <div className="links">
          {!inSite && <Link href={sitePath(a.alue)}>Avaa kohde</Link>}
          {kp && <a href={kp} target="_blank" rel="noopener">Näytä kartalla (MML Karttapaikka)</a>}
          {ev.some((t) => (t.lahde || "").includes("metsäkeskus")) && (
            <a href={METSAKESKUS_URL} target="_blank" rel="noopener">Metsänkäyttöilmoitukset (Metsäkeskuksen avoin aineisto)</a>
          )}
          <Palaute halytys={a.id} alue={a.alue} />
        </div>
        <details>
          <summary>Todisteet ({ev.length}) ja menetelmä</summary>
          <ul className="ev">
            {ev.slice(0, 40).map((t, i) => (
              <li key={i}><span>{t.kuvaus || ""}</span><span className="src">{[t.lahde, t.tunniste].filter(Boolean).join(" · ")}</span></li>
            ))}
            {ev.length > 40 && <li className="src">… ja {ev.length - 40} muuta</li>}
          </ul>
          <p className="method">{a.menetelma}</p>
        </details>
      </div>
      <div className="thumb"><Thumb t={a.thumb} /><small>rajaus</small></div>
      <StatusBox id={a.id} tila={tila} />
    </article>
  );
}
