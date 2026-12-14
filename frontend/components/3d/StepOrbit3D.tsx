"use client";

import Link from "next/link";

interface Props {
  applicationId: string;
  current: "details" | "verify" | "review";
}

const STEPS = [
  { key: "details", num: "01", label: "Loan details", href: (id: string) => `/apply/${id}` },
  { key: "verify", num: "02", label: "Video & KYC", href: (id: string) => `/apply/${id}/verify` },
  { key: "review", num: "03", label: "Review & submit", href: (id: string) => `/apply/${id}/review` },
] as const;

export function StepOrbit3D({ applicationId, current }: Props) {
  const currentIdx = STEPS.findIndex((s) => s.key === current);

  return (
    <nav className="step-orbit" aria-label="Application progress">
      {STEPS.map((step, idx) => {
        const state =
          idx < currentIdx ? "done" : idx === currentIdx ? "active" : "upcoming";
        return (
          <Link
            key={step.key}
            href={step.href(applicationId)}
            className={`orbit-node orbit-node-${state}`}
            aria-current={state === "active" ? "step" : undefined}
          >
            <span className="orbit-num">{step.num}</span>
            <span className="orbit-label">{step.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
