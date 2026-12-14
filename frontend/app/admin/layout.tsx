import type { ReactNode } from "react";

import { LoanWizardSubShell } from "@/components/LoanWizardSubShell";
import { AdminProvider } from "@/components/admin/AdminProvider";

export const metadata = { title: "Loan Wizard (demo): reviewer" };

export default function AdminLayout({ children }: { children: ReactNode }) {
  return (
    <AdminProvider>
      <LoanWizardSubShell area="admin">
        <main className="page page-wide">{children}</main>
      </LoanWizardSubShell>
    </AdminProvider>
  );
}
