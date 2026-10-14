"use client";
import { fmtD, MONTHS, shortLevel } from "@/lib/fmt";
import type { AikajanaTapahtuma } from "@/lib/types";
import { useTip } from "./Tip";

const X0 = 120, X1 = 975, W = 1000, H = 280, LANE_Y = [90, 215];
const LANES = [
  { name: "Paperilla", test: (e: AikajanaTapahtuma) => e.lahde === "ilmoitettu" },
  { name: "Satelliitti", test: (e: AikajanaTapahtuma) => e.lahde !== "ilmoitettu" },
];

/** Milloin kukin hälytys olisi syntynyt (takautuva ajo kahden viikon välein 2025 alusta). `now` palvelimelta,
 *  jotta palvelin- ja selainrenderöinti ovat samat. */
export function Timeline({ events, now }: { events: AikajanaTapahtuma[]; now: string }) {
  const { show, hide, tip } = useTip();
  const t0 = Date.UTC(2025, 0, 1), n = new Date(now);
  const t1 = Date.UTC(n.getUTCFullYear(), n.getUTCMonth() + 1, 1);
  const X = (iso: string) => X0 + ((Date.parse(iso + "T00:00:00Z") - t0) / (t1 - t0)) * (X1 - X0);
  const months: { x: number; m: number; y: number }[] = [];
  for (let d = new Date(t0); d.getTime() < t1; d.setUTCMonth(d.getUTCMonth() + 1))
    months.push({ x: X(d.toISOString().slice(0, 10)), m: d.getUTCMonth(), y: d.getUTCFullYear() });
  const placed: { x: number; slot: number }[][] = [[], []];
  const sorted = [...events].sort((a, b) => a.pvm.localeCompare(b.pvm));
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" style={{ minWidth: 720, width: "100%", height: "auto", display: "block" }}>
        <title>Aikajana: milloin kukin hälytys olisi syntynyt</title>
        {months.map(({ x, m, y }) => (
          <g key={`${y}-${m}`}>
            <line x1={x} x2={x} y1={34} y2={H - 20} stroke={m === 0 ? "var(--axis)" : "var(--line)"} strokeWidth={1} />
            {m % 2 === 0 && <text x={x + 3} y={26} className="tick">{m === 0 ? `${MONTHS[m]} ${y}` : MONTHS[m]}</text>}
          </g>
        ))}
        {LANES.map((l, i) => (
          <g key={l.name}>
            <line x1={X0} x2={X1} y1={LANE_Y[i]} y2={LANE_Y[i]} stroke="var(--axis)" strokeWidth={1} />
            <text x={0} y={LANE_Y[i] + 4} className="lane-label">{l.name}</text>
          </g>
        ))}
        {sorted.map((e, k) => {
          const li = LANES.findIndex((l) => l.test(e));
          const x = X(e.pvm), y = LANE_Y[li];
          // Nimilaput vuorotellen ylös ja alas, ja kauemmas jos lähellä on jo lappu
          const near = placed[li].filter((p) => Math.abs(p.x - x) < 120);
          const slot = [0, 1, 2, 3].find((s) => !near.some((p) => p.slot === s)) ?? near.length % 4;
          placed[li].push({ x, slot });
          const up = slot % 2 === 0, lvl = Math.floor(slot / 2);
          const ty = up ? y - 18 - lvl * 30 : y + 26 + lvl * 30;
          const anchor = x > X1 - 70 ? "end" : x < X0 + 40 ? "start" : "middle";
          const m = e.otsikko.match(/(\d[\d  ]*(?:,\d)?(?:–\d[\d  ]*)?) (ha|m²)/);
          const tipNode = (
            <>
              <div className="t-date">työkalu olisi hälyttänyt {fmtD(e.pvm)} · tapahtuma {fmtD(e.tapahtuma)}</div>
              <div className="t-val">{e.otsikko}</div>
            </>
          );
          return (
            <g key={k} className="tl-ev" tabIndex={0} role="img" aria-label={`${fmtD(e.pvm)}: ${e.otsikko}`}
              onPointerMove={(ev) => show(ev, tipNode)} onFocus={(ev) => show(ev, tipNode)} onPointerLeave={hide} onBlur={hide}>
              <rect x={x - 12} y={y - 12} width={24} height={24} className="hit" />
              <rect x={x - 6} y={y - 6} width={12} height={12} transform={`rotate(45 ${x} ${y})`} className="mark"
                fill={e.prioriteetti === "seuranta" ? "var(--follow)" : "var(--high)"} stroke="var(--sheet)" strokeWidth={2} />
              <line x1={x} x2={x} y1={up ? y - 8 : y + 8} y2={up ? ty + 4 : ty - 12} stroke="var(--axis)" />
              <text x={x} y={ty} textAnchor={anchor} className="ev-label">{`${fmtD(e.pvm).slice(0, -5)} ${shortLevel(e)}`}</text>
              {m && <text x={x} y={ty + 13} textAnchor={anchor} className="ev-sub">{`${m[1]} ${m[2]}`}</text>}
            </g>
          );
        })}
      </svg>
      {tip}
    </>
  );
}
