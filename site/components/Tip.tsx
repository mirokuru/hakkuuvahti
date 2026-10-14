"use client";
import { useCallback, useLayoutEffect, useRef, useState, type ReactNode } from "react";

// Kaavioiden ja aikajanan työkaluvihje: osoittimen vieressä, näppäimistöllä kohdistetun elementin vieressä.
type Anchor = { x: number; y: number; byPointer: boolean; rect?: DOMRect };

export function useTip() {
  const [content, setContent] = useState<ReactNode>(null);
  const [anchor, setAnchor] = useState<Anchor | null>(null);
  const show = useCallback((evt: React.PointerEvent | React.FocusEvent | { target: Element }, node: ReactNode) => {
    const pe = evt as React.PointerEvent;
    const byPointer = "clientX" in pe && typeof pe.clientX === "number";
    setAnchor(byPointer ? { x: pe.clientX, y: pe.clientY, byPointer } : { x: 0, y: 0, byPointer, rect: (evt.target as Element).getBoundingClientRect() });
    setContent(node);
  }, []);
  const hide = useCallback(() => setContent(null), []);
  const tip = content ? <TipBox anchor={anchor!}>{content}</TipBox> : null;
  return { show, hide, tip };
}

function TipBox({ anchor, children }: { anchor: Anchor; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState({ left: -9999, top: 0 });
  useLayoutEffect(() => {
    const r = ref.current!.getBoundingClientRect();
    let x = anchor.byPointer ? anchor.x + 14 : anchor.rect!.right + 8;
    let y = anchor.byPointer ? anchor.y + 14 : anchor.rect!.top;
    if (x + r.width > innerWidth - 8) x = Math.max(8, x - r.width - 28);
    if (y + r.height > innerHeight - 8) y = Math.max(8, innerHeight - r.height - 8);
    setPos({ left: x, top: y });
  }, [anchor]);
  return <div className="tip" ref={ref} style={pos}>{children}</div>;
}
