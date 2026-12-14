import type { ReactNode } from "react";

import "./globals.css";

const FONTS_URL =
  "https://fonts.googleapis.com/css2?family=Geist+Mono:wght@500&family=Instrument+Serif:ital@1&family=Inter+Tight:wght@400..700&display=swap";

export const metadata = {
  title: "Loan Wizard — Deterministic Lending & V-CIP Platform",
  description:
    "Interactive lending workflow powered by deterministic policy rules, risk scoring, and auditable video verification.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link rel="stylesheet" href={FONTS_URL} />
      </head>
      <body>{children}</body>
    </html>
  );
}
