"use client";
import { useState } from "react";
import { annaPalaute } from "@/app/actions";
import { authClient, kirjaudu } from "@/lib/auth-client";

/** Palautepainike ja -lomake. Palaute vaatii Google-kirjautumisen ja menee vain ylläpitäjille. */
export function Palaute({ halytys, alue, label = "Anna palautetta" }: { halytys?: string; alue?: string; label?: string }) {
  const { data } = authClient.useSession();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!open) return (
    <span>
      <button type="button" className="linkbtn" onClick={() => { setOpen(true); setMsg(null); }}>{label}</button>
      {msg && <span className="small" role="status"> {msg}</span>}
    </span>
  );
  const send = async () => {
    setBusy(true);
    try {
      const r = await annaPalaute({ halytys, alue }, text);
      if (r.ok) { setText(""); setOpen(false); setMsg("Kiitos, palaute on lähetetty."); } else setMsg(r.virhe);
    } catch {
      setMsg("Lähetys ei onnistunut. Yritä hetken päästä uudelleen.");
    }
    setBusy(false);
  };
  return (
    <div className="feedback">
      {data ? (
        <>
          <textarea rows={4} maxLength={4000} aria-label="Palaute" autoFocus value={text} onChange={(e) => setText(e.target.value)}
            placeholder="Onko hälytys väärä, puuttuuko jotain, tiedätkö alueesta lisää? Älä kirjoita muiden henkilötietoja tai luottamuksellisia lähteitä." />
          <div className="row">
            <button type="button" className="btn" disabled={busy || !text.trim()} onClick={send}>{busy ? "Lähetetään…" : "Lähetä"}</button>
            <button type="button" className="linkbtn" onClick={() => setOpen(false)}>Peruuta</button>
            <span className="small">Palaute näkyy vain palvelun ylläpitäjille nimelläsi ja sähköpostiosoitteellasi.</span>
          </div>
        </>
      ) : (
        <div className="row">
          <span className="small">Palautteen antaminen vaatii kirjautumisen, jotta ylläpitäjä voi tarvittaessa kysyä lisää.</span>
          <button type="button" className="btn" onClick={kirjaudu}>Kirjaudu Google-tilillä</button>
          <button type="button" className="linkbtn" onClick={() => setOpen(false)}>Peruuta</button>
        </div>
      )}
      {msg && <p className="small" role="alert">{msg}</p>}
    </div>
  );
}
