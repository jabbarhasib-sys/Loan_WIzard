import type { ReactNode } from "react";

import { LoanWizardSubShell } from "@/components/LoanWizardSubShell";

export default function ApplyLayout({ children }: { children: ReactNode }) {
  return (
    <LoanWizardSubShell area="applicant">
      <main className="page">{children}</main>
    </LoanWizardSubShell>
  );
}
