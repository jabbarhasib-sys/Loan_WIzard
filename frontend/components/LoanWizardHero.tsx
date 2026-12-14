"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import type { SVGProps } from "react";

import FluxPay, {
  type FluxPayNavItem,
  type FluxPayStat,
  type FluxPayTransfer,
} from "@/components/ui/fluxpay";
import { ApiRequestError, api, toApiRequestError } from "@/lib/api";

import { ErrorSummary } from "./ErrorSummary";

const NAV_ITEMS: FluxPayNavItem[] = [
  { label: "Platform", href: "/", active: true },
  { label: "Workflow", href: "#workflow" },
  { label: "Simulator", href: "#simulator" },
  { label: "Policy", href: "#policy" },
  { label: "Reviewer", href: "/admin" },
];

const UNDERWRITING_FEED: FluxPayTransfer[] = [
  {
    route: "Bengaluru (KA) → Salaried",
    from: { code: "INR", symbol: "₹", amount: 400000, decimals: 0 },
    to: { code: "EMI/MO", symbol: "₹", decimals: 0 },
    rate: 0.04615,
    rateLabel: "10.0% P.A. · 24 MO",
    settled: "Policy Pass · Low Risk",
  },
  {
    route: "Mumbai (MH) → Self-Employed",
    from: { code: "INR", symbol: "₹", amount: 650000, decimals: 0 },
    to: { code: "EMI/MO", symbol: "₹", decimals: 0 },
    rate: 0.03321,
    rateLabel: "12.0% P.A. · 36 MO",
    settled: "FOIR Verified · 31%",
  },
  {
    route: "Delhi (DL) → Salaried",
    from: { code: "INR", symbol: "₹", amount: 250000, decimals: 0 },
    to: { code: "EMI/MO", symbol: "₹", decimals: 0 },
    rate: 0.08792,
    rateLabel: "10.0% P.A. · 12 MO",
    settled: "KYC & Liveness Passed",
  },
  {
    route: "Hyderabad (TG) → Resized",
    from: { code: "INR", symbol: "₹", amount: 900000, decimals: 0 },
    to: { code: "EMI/MO", symbol: "₹", decimals: 0 },
    rate: 0.02379,
    rateLabel: "15.0% P.A. · 60 MO",
    settled: "Auto-Resized Offer",
  },
];

function LoanWizardLogo(props: SVGProps<SVGSVGElement>) {
  const gradient = useId();
  return (
    <svg viewBox="0 0 40 40" fill="none" aria-hidden="true" focusable="false" {...props}>
      <defs>
        <linearGradient id={gradient} x1="4" y1="36" x2="36" y2="4" gradientUnits="userSpaceOnUse">
          <stop stopColor="#79bdff" />
          <stop offset="1" stopColor="#e4f4ff" />
        </linearGradient>
      </defs>
      <path d="M15.5 3h11.5L15 21H3.5z" fill={`url(#${gradient})`} />
      <path d="M25 19h11.5L24.5 37H13z" fill={`url(#${gradient})`} opacity="0.8" />
    </svg>
  );
}

export function LoanWizardHero() {
  const router = useRouter();
  const idempotencyKey = useRef(
    typeof crypto !== "undefined" ? crypto.randomUUID() : `lw-${Date.now()}`,
  );
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<ApiRequestError | null>(null);
  const [ruleCount, setRuleCount] = useState<number>(22);
  const [rulesVersion, setRulesVersion] = useState<string>("v1.0.0");

  useEffect(() => {
    let cancelled = false;
    fetch("/api/policy", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { rule_ids?: string[]; rules_version?: string } | null) => {
        if (cancelled || !data) return;
        if (Array.isArray(data.rule_ids) && data.rule_ids.length > 0) {
          setRuleCount(data.rule_ids.length);
        }
        if (typeof data.rules_version === "string" && data.rules_version) {
          setRulesVersion(`v${data.rules_version.split("+")[0]}`);
        }
      })
      .catch(() => {
        // Keep defaults if backend is offline during static render
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleStart() {
    if (starting) return;
    setStarting(true);
    setError(null);
    try {
      const application = await api.startApplication(idempotencyKey.current);
      router.push(`/apply/${application.application_id}`);
    } catch (caught) {
      setError(toApiRequestError(caught));
      setStarting(false);
    }
  }

  const stats: FluxPayStat[] = [
    { value: ruleCount, label: `deterministic rules (${rulesVersion})` },
    { value: 5, label: "verified KYC & bureau checks" },
    { value: 100, suffix: "%", label: "auditable human decisions" },
  ];

  return (
    <div className="w-full">
      <FluxPay
        brandName="Loan Wizard"
        logo={<LoanWizardLogo />}
        logoHref="/"
        badge="Synthetic Demo · Deterministic Lending & V-CIP Platform"
        titleLines={["Lending That *Moves With*", "*Verified Facts*, Built for Trust"]}
        titleLinesPhone={["Lending That *Moves*", "*With Verified Facts*,", "Built for Trust"]}
        navItems={NAV_ITEMS}
        signUp={{ label: "Reviewer", href: "/admin/login" }}
        primaryAction={{
          label: starting ? "Starting…" : "Start application",
          href: "#start",
          onClick: handleStart,
          disabled: starting,
        }}
        secondaryAction={{ label: "Explore workflow", href: "#workflow" }}
        stats={stats}
        transfers={UNDERWRITING_FEED}
        transferTitle="Live underwriting"
        transferLabel="Example loan applications passing KYC, policy rules, and deterministic offer pricing"
        transferSteps={["Verified", "Priced", "Ready"]}
        sendLabel="Principal"
        receiveLabel="Est. EMI"
        locale="en-IN"
        fonts={{
          sans: "'Inter Tight', var(--font-sans, ui-sans-serif, system-ui, sans-serif)",
          serif: "'Instrument Serif', var(--font-serif, ui-serif, Georgia, serif)",
          mono: "'Geist Mono', var(--font-mono, ui-monospace, monospace)",
        }}
      />
      {error && (
        <div className="mx-auto max-w-2xl px-4 pt-4">
          <ErrorSummary error={error} />
        </div>
      )}
    </div>
  );
}
