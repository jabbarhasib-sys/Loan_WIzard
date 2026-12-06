import type { ReactNode } from "react";

import { AdminProvider } from "@/components/admin/AdminProvider";

export const metadata = { title: "Loan Wizard (demo): reviewer" };

export default function AdminLayout({ children }: { children: ReactNode }) {
  return (
    <AdminProvider>
      <main className="page page-wide">{children}</main>
    </AdminProvider>
  );
}
