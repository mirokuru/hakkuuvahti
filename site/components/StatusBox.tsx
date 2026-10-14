"use client";
import { useState } from "react";
import { tallennaTila } from "@/app/actions";
import { authClient } from "@/lib/auth-client";
import { fmtD } from "@/lib/fmt";
import { STATES, stateLabel, voiMuokata, type Tila } from "@/lib/tilat-yhteiset";

/** Käsittelytila: kaikille näkyvä, muokkaajille ja ylläpitäjille muokattava. */
export function StatusBox({ id, tila }: { id: string; tila?: Tila }) {
  const { data } = authClient.useSession();
  const edit = voiMuokata((data?.user as { rooli?: string } | undefined)?.rooli);
  const [cur, setCur] = useState(tila);
  const [sel, setSel] = useState(tila?.tila || "uusi");
  const [note, setNote] = useState(tila?.huomio || "");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!edit) {
    if (!cur || (cur.tila === "uusi" && !cur.huomio)) return null;
    return (
      <div className="status">
        <div className="ro">
          <b>Käsittely: {stateLabel(cur.tila)}</b><span className="src"> · {fmtD(cur.muokattu)}</span>
          {cur.huomio && <p className="small">{cur.huomio}</p>}
        </div>
      </div>
    );
  }
  const save = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await tallennaTila(id, sel, note);
      if (r.ok) { setCur(r.tila); setMsg("Tallennettu."); } else setMsg(r.virhe);
    } catch {
      setMsg("Tallennus ei onnistunut. Yritä hetken päästä uudelleen.");
    }
    setBusy(false);
  };
  return (
    <div className="status">
      <select aria-label="Käsittelyn tila" value={sel} onChange={(e) => setSel(e.target.value)}>
        {STATES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
      <textarea rows={1} aria-label="Huomio" maxLength={2000} placeholder="Huomio muille: mitä selvitit, kenelle ilmoitit…"
        value={note} onChange={(e) => setNote(e.target.value)} />
      <button type="button" className="btn" disabled={busy} onClick={save}>{busy ? "Tallennetaan…" : "Tallenna"}</button>
      <div className="who" role="status">{msg ?? (cur ? `Muokattu ${fmtD(cur.muokattu)}` : "Ei vielä käsitelty.")} Tila ja huomio näkyvät kaikille sivun lukijoille.</div>
    </div>
  );
}
