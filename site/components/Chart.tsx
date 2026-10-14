"use client";
import { useRef, useState } from "react";
import { fmtD, fmtHa, MONTHS } from "@/lib/fmt";
import type { Sarja } from "@/lib/types";
import { useTip } from "./Tip";

const W = 1000, H = 370, L = 56, R = 830, T = 32, B = 322;
const S = [
  { key: "vyohyke", name: "Vyöhyke", color: "var(--s1)" },
  { key: "vyohyke_herkka", name: "Vyöhyke, herkkä", color: "var(--s2)" },
  { key: "kontrolli_skaalattu", name: "Kontrolli", color: "var(--s3)" },
] as const;

/** Vahvistettu muutos hehtaareina viikoittain; osoitin tai nuolinäppäimet näyttävät viikon arvot. */
export function Chart({ sr }: { sr: Sarja }) {
  const { show, hide, tip } = useTip();
  const svgRef = useRef<SVGSVGElement>(null);
  const dates = sr.viikot, n = dates.length;
  const [idx, setIdx] = useState<number | null>(null);
  const vmax = Math.max(60, ...S.map((s) => Math.max(...sr[s.key])));
  const stepY = [10, 20, 50, 100, 200].find((s) => vmax / s <= 6) || 500;
  const yMax = Math.ceil((vmax * 1.08) / stepY) * stepY;
  const X = (i: number) => L + (i / Math.max(1, n - 1)) * (R - L), Y = (v: number) => B - (v / yMax) * (B - T);
  const ticks: number[] = [];
  for (let v = 0; v <= yMax; v += stepY) ticks.push(v);
  const ends = S.map((s) => ({ s, v: sr[s.key][n - 1], y: Y(sr[s.key][n - 1]) })).sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 30) ends[i].y = ends[i - 1].y + 30;

  const at = (i: number, evt: React.PointerEvent | React.FocusEvent | { target: Element }) => {
    const j = Math.max(0, Math.min(n - 1, i));
    setIdx(j);
    show(evt, (
      <>
        <div className="t-date">viikko {fmtD(dates[j])}</div>
        {S.map((s) => (
          <div key={s.key} className="row"><i className="key-line" style={{ background: s.color }} /><span className="t-val">{fmtHa(sr[s.key][j])} ha</span><span>{s.name}</span></div>
        ))}
      </>
    ));
  };
  const off = () => { hide(); setIdx(null); };
  return (
    <>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} role="img" style={{ minWidth: 620, width: "100%", height: "auto", display: "block", touchAction: "pan-y" }}>
        <title>Vahvistettu muutos hehtaareina viikoittain</title>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={R} y1={Y(v)} y2={Y(v)} stroke={v ? "var(--line)" : "var(--axis)"} />
            <text x={L - 8} y={Y(v) + 4} textAnchor="end" className="tick">{v}</text>
          </g>
        ))}
        <text x={L - 8} y={T - 16} textAnchor="end" className="tick">ha</text>
        {([[50, "50 ha · laaja raivaus"], [200, "200 ha · YVA-kynnys"]] as const).filter(([v]) => v <= yMax).map(([v, lab]) => (
          <g key={v}>
            <line x1={L} x2={R} y1={Y(v)} y2={Y(v)} stroke="var(--muted)" strokeDasharray="2 4" />
            <text x={L + 6} y={Y(v) - 6} className="tick">{lab}</text>
          </g>
        ))}
        {dates.map((d, i) => d.slice(8) <= "07" && ["01", "04", "07", "10"].includes(d.slice(5, 7)) ? (
          <g key={d}>
            <line x1={X(i)} x2={X(i)} y1={B} y2={B + 5} stroke="var(--axis)" />
            <text x={X(i)} y={B + 20} textAnchor="middle" className="tick">{`${MONTHS[+d.slice(5, 7) - 1]} ${d.slice(2, 4)}`}</text>
          </g>
        ) : null)}
        {S.map((s) => (
          <polyline key={s.key} points={sr[s.key].map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ")}
            fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" />
        ))}
        {ends.map((e) => (
          <g key={e.s.key}>
            <circle cx={R} cy={Y(e.v)} r={4} fill={e.s.color} stroke="var(--sheet)" strokeWidth={2} />
            <text x={R + 10} y={e.y} className="ev-label">{fmtHa(e.v)} ha</text>
            <text x={R + 10} y={e.y + 14} className="ev-sub">{e.s.name}</text>
          </g>
        ))}
        {idx != null && (
          <>
            <line x1={X(idx)} x2={X(idx)} y1={T} y2={B} stroke="var(--muted)" />
            {S.map((s) => <circle key={s.key} cx={X(idx)} cy={Y(sr[s.key][idx])} r={4} fill={s.color} stroke="var(--sheet)" strokeWidth={2} />)}
          </>
        )}
        <rect x={L} y={T} width={R - L} height={B - T} fill="transparent" tabIndex={0} aria-label="Kaavion arvot: käytä nuolinäppäimiä"
          onPointerMove={(evt) => {
            const svg = svgRef.current!;
            const p = svg.createSVGPoint(); p.x = evt.clientX; p.y = evt.clientY;
            const loc = p.matrixTransform(svg.getScreenCTM()!.inverse());
            at(Math.round(((loc.x - L) / (R - L)) * (n - 1)), evt);
          }}
          onPointerLeave={off} onBlur={off}
          onFocus={(evt) => at(idx ?? n - 1, evt)}
          onKeyDown={(evt) => {
            if (evt.key === "ArrowLeft" || evt.key === "ArrowRight") {
              evt.preventDefault();
              at((idx ?? n - 1) + (evt.key === "ArrowRight" ? 1 : -1), { target: evt.currentTarget });
            }
          }} />
      </svg>
      {tip}
    </>
  );
}
