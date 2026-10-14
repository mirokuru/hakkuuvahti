import { THUMB, type ThumbData } from "@/lib/geo";

/** Hälytyksen rajaus pienoiskuvana mittakaavajanan kanssa (lib/geo.thumbData). */
export function Thumb({ t }: { t: ThumbData | null }) {
  if (!t) return null;
  const { W, H } = THUMB;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
      <path d={t.d} className="shape" fillRule="evenodd" />
      <ScaleBar km={t.km} s={t.s} H={H} size={Math.max(9, W / 11)} />
    </svg>
  );
}

export function ScaleBar({ km, s, H, size }: { km: number; s: number; H: number; size: number }) {
  return (
    <>
      <line x1={6} y1={H - 6} x2={6 + km * s} y2={H - 6} className="scale" />
      <text x={12 + km * s} y={H - 2} fontSize={size} fill="currentColor">{km >= 1 ? `${km} km` : `${km * 1000} m`}</text>
    </>
  );
}
