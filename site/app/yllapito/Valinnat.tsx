"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { asetaRooli, merkitsePalaute } from "@/app/actions";
import type { Rooli } from "@/lib/tilat-yhteiset";

export function KasiteltyValinta({ id, value }: { id: number; value: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [cur, setCur] = useState(value);
  return (
    <input type="checkbox" aria-label="Käsitelty" checked={cur} disabled={busy} onChange={async (e) => {
      const v = e.target.checked;
      setBusy(true);
      setCur(v);
      const r = await merkitsePalaute(id, v);
      if (!r.ok) { alert(r.virhe); setCur(!v); }
      router.refresh();
      setBusy(false);
    }} />
  );
}

export function RooliValinta({ id, value, roolit, itse }: { id: string; value: string; roolit: [Rooli, string][]; itse: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [cur, setCur] = useState(value);
  return (
    <select aria-label="Rooli" value={cur} disabled={busy || itse} onChange={async (e) => {
      const v = e.target.value as Rooli;
      setBusy(true);
      setCur(v);
      const r = await asetaRooli(id, v);
      if (!r.ok) { alert(r.virhe); setCur(value); }
      router.refresh();
      setBusy(false);
    }}>
      {roolit.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
    </select>
  );
}
