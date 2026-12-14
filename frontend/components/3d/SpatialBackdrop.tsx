"use client";

import { useEffect, useRef } from "react";

interface Vec3 {
  x: number;
  y: number;
  z: number;
}

const PHI = (1 + Math.sqrt(5)) / 2;

const ICOSA_VERTS: Vec3[] = [
  { x: -1, y: PHI, z: 0 },
  { x: 1, y: PHI, z: 0 },
  { x: -1, y: -PHI, z: 0 },
  { x: 1, y: -PHI, z: 0 },
  { x: 0, y: -1, z: PHI },
  { x: 0, y: 1, z: PHI },
  { x: 0, y: -1, z: -PHI },
  { x: 0, y: 1, z: -PHI },
  { x: PHI, y: 0, z: -1 },
  { x: PHI, y: 0, z: 1 },
  { x: -PHI, y: 0, z: -1 },
  { x: -PHI, y: 0, z: 1 },
].map((v) => {
  const len = Math.hypot(v.x, v.y, v.z);
  return { x: v.x / len, y: v.y / len, z: v.z / len };
});

const ICOSA_EDGES: [number, number][] = [
  [0, 11], [0, 5], [0, 1], [0, 7], [0, 10],
  [1, 5], [5, 11], [11, 10], [10, 7], [7, 1],
  [3, 9], [3, 4], [3, 2], [3, 6], [3, 8],
  [4, 9], [2, 4], [6, 2], [8, 6], [9, 8],
  [4, 5], [5, 9], [9, 1], [1, 8], [8, 7],
  [7, 6], [6, 10], [10, 2], [2, 11], [11, 4],
];

function rotatePoint(p: Vec3, rx: number, ry: number): Vec3 {
  // Rotate Y
  const cosY = Math.cos(ry);
  const sinY = Math.sin(ry);
  const x1 = p.x * cosY + p.z * sinY;
  const z1 = -p.x * sinY + p.z * cosY;

  // Rotate X
  const cosX = Math.cos(rx);
  const sinX = Math.sin(rx);
  const y2 = p.y * cosX - z1 * sinX;
  const z2 = p.y * sinX + z1 * cosX;

  return { x: x1, y: y2, z: z2 };
}

export function SpatialBackdrop() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let rafId = 0;
    let width = 0;
    let height = 0;

    const pointer = { x: 0, y: 0, tx: 0, ty: 0 };

    const stars = Array.from({ length: 72 }, (_, idx) => ({
      x: Math.sin(idx * 12.9898) * 1.4,
      y: Math.cos(idx * 78.233) * 1.4,
      z: ((idx * 37) % 100) / 100 - 0.5,
      size: 1 + (idx % 3) * 0.7,
      hue: idx % 2 === 0 ? "99, 102, 241" : "34, 211, 238",
    }));

    function resize() {
      if (!canvas) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx?.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function onPointerMove(e: PointerEvent) {
      pointer.tx = (e.clientX / Math.max(1, width) - 0.5) * 2;
      pointer.ty = (e.clientY / Math.max(1, height) - 0.5) * 2;
    }

    resize();
    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", onPointerMove, { passive: true });

    let angleY = 0.4;
    let angleX = 0.25;

    function drawFrame() {
      if (!ctx) return;
      ctx.clearRect(0, 0, width, height);

      pointer.x += (pointer.tx - pointer.x) * 0.05;
      pointer.y += (pointer.ty - pointer.y) * 0.05;

      if (!reducedMotion) {
        angleY += 0.0022;
        angleX += 0.0011;
      }

      const rx = angleX + pointer.y * 0.35;
      const ry = angleY + pointer.x * 0.45;

      // Ambient 3D starfield
      for (const star of stars) {
        const rotated = rotatePoint(star, rx * 0.35, ry * 0.35);
        const depth = 2.6 + rotated.z;
        if (depth <= 0.2) continue;
        const scale = 1 / depth;
        const sx = width * 0.5 + rotated.x * width * 0.42 * scale;
        const sy = height * 0.5 + rotated.y * height * 0.42 * scale;
        const alpha = Math.max(0.08, Math.min(0.6, (1 - rotated.z) * 0.32));
        ctx.fillStyle = `rgba(${star.hue}, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(sx, sy, star.size * scale * 1.4, 0, Math.PI * 2);
        ctx.fill();
      }

      // Background 3D wireframe polyhedron centered gracefully to the upper-right
      const cx = width > 720 ? width * 0.78 : width * 0.5;
      const cy = width > 720 ? height * 0.34 : height * 0.24;
      const radius = Math.min(width, height) * 0.28;

      const projected = ICOSA_VERTS.map((v) => {
        const r = rotatePoint(v, rx, ry);
        const p = 3.2 / (3.2 - r.z);
        return {
          x: cx + r.x * radius * p,
          y: cy + r.y * radius * p,
          z: r.z,
        };
      });

      ctx.lineWidth = 1;
      for (const [i, j] of ICOSA_EDGES) {
        const a = projected[i];
        const b = projected[j];
        const avgZ = (a.z + b.z) * 0.5;
        const alpha = Math.max(0.04, Math.min(0.24, (avgZ + 1.2) * 0.1));
        ctx.strokeStyle = `rgba(99, 102, 241, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }

      for (const pt of projected) {
        const alpha = Math.max(0.12, Math.min(0.55, (pt.z + 1.2) * 0.22));
        ctx.fillStyle = `rgba(34, 211, 238, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, 2.2, 0, Math.PI * 2);
        ctx.fill();
      }

      if (!reducedMotion) {
        rafId = window.requestAnimationFrame(drawFrame);
      }
    }

    drawFrame();

    return () => {
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, []);

  return <canvas ref={canvasRef} className="spatial-backdrop" aria-hidden="true" />;
}
