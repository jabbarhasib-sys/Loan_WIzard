"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { Tilt3DCard } from "./Tilt3DCard";

function estimateEmi(principal: number, annualRatePct: number, months: number): number {
  const r = annualRatePct / 12 / 100;
  if (r === 0) return Math.round(principal / months);
  const factor = Math.pow(1 + r, months);
  return Math.round((principal * r * factor) / (factor - 1));
}

function formatInr(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
}

const CUBE_NODES: [number, number, number][] = [
  [-1, -1, -1],
  [1, -1, -1],
  [1, 1, -1],
  [-1, 1, -1],
  [-1, -1, 1],
  [1, -1, 1],
  [1, 1, 1],
  [-1, 1, 1],
];

const CUBE_EDGES: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 0],
  [4, 5], [5, 6], [6, 7], [7, 4],
  [0, 4], [1, 5], [2, 6], [3, 7],
];

const INNER_OCTA: [number, number, number][] = [
  [0, 1.35, 0],
  [0, -1.35, 0],
  [1.35, 0, 0],
  [-1.35, 0, 0],
  [0, 0, 1.35],
  [0, 0, -1.35],
];

const OCTA_EDGES: [number, number][] = [
  [0, 2], [0, 3], [0, 4], [0, 5],
  [1, 2], [1, 3], [1, 4], [1, 5],
  [2, 4], [4, 3], [3, 5], [5, 2],
];

export function InteractiveLoanPrism() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [amount, setAmount] = useState(400000);
  const [tenure, setTenure] = useState(24);
  const [band, setBand] = useState<"low" | "medium" | "high">("low");
  const dragRef = useRef({ active: false, lastX: 0, lastY: 0, vx: 0.008, vy: 0.011 });
  const rotRef = useRef({ rx: 0.45, ry: 0.65 });

  const rate = band === "low" ? 10.0 : band === "medium" ? 12.0 : 15.0;
  const emi = useMemo(() => estimateEmi(amount, rate, tenure), [amount, rate, tenure]);
  const totalPayable = emi * tenure;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let rafId = 0;

    function project(pt: [number, number, number], rx: number, ry: number, size: number) {
      const cosY = Math.cos(ry);
      const sinY = Math.sin(ry);
      const x1 = pt[0] * cosY + pt[2] * sinY;
      const z1 = -pt[0] * sinY + pt[2] * cosY;

      const cosX = Math.cos(rx);
      const sinX = Math.sin(rx);
      const y2 = pt[1] * cosX - z1 * sinX;
      const z2 = pt[1] * sinX + z1 * cosX;

      const perspective = 3.8 / (3.8 - z2);
      return {
        x: size * 0.5 + x1 * size * 0.19 * perspective,
        y: size * 0.5 + y2 * size * 0.19 * perspective,
        z: z2,
      };
    }

    function render() {
      if (!canvas || !ctx) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const cssSize = 230;
      if (canvas.width !== cssSize * dpr) {
        canvas.width = cssSize * dpr;
        canvas.height = cssSize * dpr;
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cssSize, cssSize);

      if (!dragRef.current.active && !reducedMotion) {
        const speedBoost = 0.7 + (amount / 1500000) * 0.9;
        rotRef.current.ry += dragRef.current.vx * speedBoost;
        rotRef.current.rx += dragRef.current.vy * 0.65;
        dragRef.current.vx += (0.008 - dragRef.current.vx) * 0.03;
        dragRef.current.vy += (0.005 - dragRef.current.vy) * 0.03;
      }

      const { rx, ry } = rotRef.current;

      // Ambient core glow
      const glowColor =
        band === "low"
          ? "rgba(34, 211, 238, 0.25)"
          : band === "medium"
            ? "rgba(99, 102, 241, 0.28)"
            : "rgba(245, 158, 11, 0.25)";
      const grad = ctx.createRadialGradient(
        cssSize * 0.5,
        cssSize * 0.5,
        8,
        cssSize * 0.5,
        cssSize * 0.5,
        cssSize * 0.44,
      );
      grad.addColorStop(0, glowColor);
      grad.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, cssSize, cssSize);

      // Outer wireframe cube
      const cubePts = CUBE_NODES.map((p) => project(p, rx, ry, cssSize));
      ctx.lineWidth = 1.4;
      for (const [i, j] of CUBE_EDGES) {
        const a = cubePts[i];
        const b = cubePts[j];
        const alpha = Math.max(0.22, Math.min(0.85, (a.z + b.z + 2.5) * 0.22));
        ctx.strokeStyle = `rgba(129, 140, 248, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }

      // Inner octahedron counter-rotating
      const octaPts = INNER_OCTA.map((p) => project(p, -rx * 1.15, ry * 1.35, cssSize));
      ctx.lineWidth = 1.8;
      const innerStroke =
        band === "low"
          ? "34, 211, 238"
          : band === "medium"
            ? "167, 139, 250"
            : "251, 191, 36";
      for (const [i, j] of OCTA_EDGES) {
        const a = octaPts[i];
        const b = octaPts[j];
        const alpha = Math.max(0.35, Math.min(0.95, (a.z + b.z + 2.8) * 0.25));
        ctx.strokeStyle = `rgba(${innerStroke}, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }

      for (const p of [...cubePts, ...octaPts]) {
        ctx.fillStyle = `rgba(${innerStroke}, 0.9)`;
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }

      if (!reducedMotion) {
        rafId = window.requestAnimationFrame(render);
      }
    }

    render();
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [amount, band]);

  function onPointerDown(e: React.PointerEvent<HTMLCanvasElement>) {
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current.active = true;
    dragRef.current.lastX = e.clientX;
    dragRef.current.lastY = e.clientY;
  }

  function onPointerMove(e: React.PointerEvent<HTMLCanvasElement>) {
    if (!dragRef.current.active) return;
    const dx = e.clientX - dragRef.current.lastX;
    const dy = e.clientY - dragRef.current.lastY;
    dragRef.current.lastX = e.clientX;
    dragRef.current.lastY = e.clientY;
    rotRef.current.ry += dx * 0.014;
    rotRef.current.rx += dy * 0.014;
    dragRef.current.vx = dx * 0.008;
    dragRef.current.vy = dy * 0.008;
  }

  function onPointerUp(e: React.PointerEvent<HTMLCanvasElement>) {
    dragRef.current.active = false;
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      // ignore if already released
    }
  }

  return (
    <Tilt3DCard className="prism-stage glass-panel" intensity={7}>
      <div className="prism-header">
        <span className="prism-pill">Interactive 3D Offer Preview</span>
        <span className="prism-drag-hint">Drag 3D vault to rotate</span>
      </div>

      <div className="prism-grid">
        <div className="prism-canvas-wrap">
          <canvas
            ref={canvasRef}
            className="prism-canvas"
            width={230}
            height={230}
            aria-label="Interactive 3D credit vault visualization"
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={onPointerUp}
          />
          <div className="prism-orbit-badge">
            <span>Est. Monthly EMI</span>
            <strong>{formatInr(emi)}</strong>
          </div>
        </div>

        <div className="prism-controls">
          <div className="sim-field">
            <div className="sim-row">
              <label htmlFor="sim-amount">Loan principal</label>
              <strong>{formatInr(amount)}</strong>
            </div>
            <input
              id="sim-amount"
              type="range"
              min={50000}
              max={1500000}
              step={25000}
              value={amount}
              onChange={(e) => setAmount(Number(e.target.value))}
            />
          </div>

          <div className="sim-field">
            <div className="sim-row">
              <label htmlFor="sim-tenure">Tenure</label>
              <strong>{tenure} months</strong>
            </div>
            <input
              id="sim-tenure"
              type="range"
              min={6}
              max={60}
              step={6}
              value={tenure}
              onChange={(e) => setTenure(Number(e.target.value))}
            />
          </div>

          <div className="sim-field">
            <span className="sim-label">Risk band preview</span>
            <div className="band-pills" role="group" aria-label="Risk band preview">
              {(
                [
                  ["low", "Low · 10%"],
                  ["medium", "Medium · 12%"],
                  ["high", "High · 15%"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={band === key ? "band-pill band-pill-active" : "band-pill"}
                  onClick={() => setBand(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="sim-metrics">
            <div>
              <span>Indicative Rate</span>
              <strong>{rate.toFixed(1)}% p.a.</strong>
            </div>
            <div>
              <span>Total Payable</span>
              <strong>{formatInr(totalPayable)}</strong>
            </div>
          </div>
        </div>
      </div>
    </Tilt3DCard>
  );
}
