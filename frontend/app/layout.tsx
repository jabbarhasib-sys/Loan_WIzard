import type { ReactNode } from "react";

import "./globals.css";

export const metadata = { title: "Loan Wizard (demo)" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="site-header">
          <span className="wordmark">Loan Wizard</span>
        </header>
        {children}
      </body>
    </html>
  );
}
