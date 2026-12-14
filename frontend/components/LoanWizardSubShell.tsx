"use client";

import { useParams, usePathname } from "next/navigation";
import { type ReactNode, useId } from "react";
import type { SVGProps } from "react";

import {
  FluxShell,
  type FluxPayNavItem,
  type FluxPayStat,
} from "@/components/ui/fluxpay";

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

export function LoanWizardSubShell({
  area,
  children,
}: {
  area: "applicant" | "admin";
  children: ReactNode;
}) {
  const pathname = usePathname() ?? "";
  const params = useParams<{ id?: string }>();
  const appId = typeof params?.id === "string" ? params.id : null;

  let navItems: FluxPayNavItem[];
  let stats: FluxPayStat[];
  let signUp: { label: string; href: string };

  if (area === "applicant" && appId) {
    const isVerify = pathname.endsWith("/verify");
    const isReview = pathname.endsWith("/review");
    const isDetails = !isVerify && !isReview;
    navItems = [
      { label: "Platform", href: "/" },
      { label: "Details", href: `/apply/${appId}`, active: isDetails },
      { label: "Video & KYC", href: `/apply/${appId}/verify`, active: isVerify },
      { label: "Review", href: `/apply/${appId}/review`, active: isReview },
      { label: "Reviewer", href: "/admin" },
    ];
    stats = [
      { value: 3, label: "guided onboarding steps" },
      { value: 22, label: "deterministic policy rules" },
      { value: 100, suffix: "%", label: "auditable decisions" },
    ];
    signUp = { label: "Reviewer", href: "/admin/login" };
  } else {
    const isLogin = pathname === "/admin/login";
    navItems = [
      { label: "Platform", href: "/" },
      { label: "Review Queue", href: "/admin", active: !isLogin },
      { label: "Sign In", href: "/admin/login", active: isLogin },
      { label: "Simulator", href: "/#simulator" },
    ];
    stats = [
      { value: 5, label: "verification providers" },
      { value: 22, label: "policy rule checks" },
      { value: 1, label: "human decision per case" },
    ];
    signUp = { label: "New Draft", href: "/" };
  }

  return (
    <FluxShell
      brandName="Loan Wizard"
      logo={<LoanWizardLogo />}
      logoHref="/"
      navItems={navItems}
      signUp={signUp}
      stats={stats}
      fonts={{
        sans: "'Inter Tight', var(--font-sans, ui-sans-serif, system-ui, sans-serif)",
        serif: "'Instrument Serif', var(--font-serif, ui-serif, Georgia, serif)",
        mono: "'Geist Mono', var(--font-mono, ui-monospace, monospace)",
      }}
    >
      {children}
    </FluxShell>
  );
}
