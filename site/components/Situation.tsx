"use client";
import { useState } from "react";
import { alertAnchor, docId } from "@/lib/fmt";
import type { CardAlert, Kohde, Tilanne } from "@/lib/types";
import { draftFor, RECIPIENTS } from "@/lib/viestit";

export function Situation({ t, k, alerts }: { t: Tilanne; k: Kohde; alerts: CardAlert[] }) {
  const sid = "tilanne_" + docId(t.id);
  const [rk, setRk] = useState(t.vastaanottajat[0]);
  // Muokatut luonnokset säilyvät vastaanottajittain, kun vaihdetaan välilehteä
  const [edits, setEdits] = useState<Record<string, { aihe: string; teksti: string }>>({});
  const d = edits[rk] ?? draftFor(rk, t, k, alerts);
  const r = RECIPIENTS[rk];
  const set = (patch: Partial<typeof d>) => setEdits({ ...edits, [rk]: { ...d, ...patch } });
  const byId = new Map(alerts.map((a) => [a.id, a]));
  const related = (t.halytykset || []).map(docId).filter((id) => byId.has(id));
  return (
    <article className="situ" id={sid}>
      <span className="warnchip">Havaittu tilanne</span>
      <h3>{t.otsikko}</h3>
      <p className="a-text">{t.kuvaus}</p>
      <ul>{t.perusteet.map((x, i) => <li key={i}>{x}</li>)}</ul>
      {related.length > 0 && (
        <div className="links">Liittyvät hälytykset:{" "}
          {related.map((id) => <a key={id} href={`#${alertAnchor(id)}`}>{byId.get(id)!.otsikko.replace(/ \([^)]*\)$/, "")}</a>)}
        </div>
      )}
      <div>
        <span className="hint" style={{ display: "block", marginBottom: 6 }}>Kenelle haluat kirjoittaa?</span>
        <div className="seg" role="group" aria-label="Vastaanottaja">
          {t.vastaanottajat.map((v) => (
            <button key={v} type="button" aria-pressed={v === rk} onClick={() => setRk(v)}>{RECIPIENTS[v]?.nimi || v}</button>
          ))}
        </div>
      </div>
      <div className="draft">
        <div className="to">
          <b>{r.nimi}</b><span className="small">{r.rooli}</span>
          {r.osoite ? <span className="addr">{r.osoite}</span> : <span className="small">Osoite: {r.ohje}</span>}
          {r.osoite && <CopyButton label="Kopioi osoite" text={() => r.osoite!} ghost />}
        </div>
        <label className="hint" htmlFor={`${sid}-aihe`}>Aihe</label>
        <input type="text" id={`${sid}-aihe`} value={d.aihe} onChange={(e) => set({ aihe: e.target.value })} />
        <label className="hint" htmlFor={`${sid}-teksti`}>Viesti (muokattava luonnos)</label>
        <textarea id={`${sid}-teksti`} value={d.teksti} onChange={(e) => set({ teksti: e.target.value })} />
        <div className="row">
          <CopyButton label="Kopioi viesti" text={() => `Aihe: ${d.aihe}\n\n${d.teksti}`} fallbackId={`${sid}-teksti`} />
          <span className="hint">Tarkista havainnot ja täydennä hakasulkeissa olevat kohdat ennen lähettämistä. Palvelu ei lähetä viestiä.</span>
        </div>
      </div>
    </article>
  );
}

function CopyButton({ label, text, ghost, fallbackId }: { label: string; text: () => string; ghost?: boolean; fallbackId?: string }) {
  const [state, setState] = useState(label);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text());
      setState("Kopioitu");
    } catch {
      const area = fallbackId ? (document.getElementById(fallbackId) as HTMLTextAreaElement | null) : null;
      area?.focus(); area?.select();
      setState("Valitse ja kopioi (Ctrl+C)");
    }
    setTimeout(() => setState(label), 2500);
  };
  return <button type="button" className={ghost ? "btn ghost" : "btn"} onClick={copy}>{state}</button>;
}
