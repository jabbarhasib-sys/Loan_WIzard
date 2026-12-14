"use client";

import { type ReactNode, useRef, useState } from "react";

interface Props {
  children: ReactNode;
  className?: string;
  intensity?: number;
}

export function Tilt3DCard({ children, className = "", intensity = 8 }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [style, setStyle] = useState<{
    rx: number;
    ry: number;
    mx: number;
    my: number;
    active: boolean;
  }>({ rx: 0, ry: 0, mx: 50, my: 50, active: false });

  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (e.pointerType !== "mouse") return;
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const px = (e.clientX - rect.left) / Math.max(1, rect.width);
    const py = (e.clientY - rect.top) / Math.max(1, rect.height);
    const ry = (px - 0.5) * intensity * 2;
    const rx = -(py - 0.5) * intensity * 2;
    setStyle({
      rx,
      ry,
      mx: px * 100,
      my: py * 100,
      active: true,
    });
  }

  function onPointerLeave() {
    setStyle((prev) => ({ ...prev, rx: 0, ry: 0, active: false }));
  }

  return (
    <div
      ref={ref}
      className={`tilt-card ${style.active ? "tilt-card-active" : ""} ${className}`.trim()}
      onPointerMove={onPointerMove}
      onPointerLeave={onPointerLeave}
      style={
        {
          "--rx": `${style.rx.toFixed(2)}deg`,
          "--ry": `${style.ry.toFixed(2)}deg`,
          "--mx": `${style.mx.toFixed(1)}%`,
          "--my": `${style.my.toFixed(1)}%`,
        } as React.CSSProperties
      }
    >
      {children}
    </div>
  );
}
