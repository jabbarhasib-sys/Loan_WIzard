"use client";

import { useRouter } from "next/navigation";
import { type ReactNode, createContext, useContext, useEffect, useMemo, useState } from "react";

interface AdminSession {
  token: string | null;
  signIn: (token: string) => void;
  signOut: () => void;
}

const AdminContext = createContext<AdminSession | null>(null);

/**
 * Holds the admin token in memory only. It is never written to storage or a cookie, so a
 * page reload signs the reviewer out. That is deliberate for a demo with a shared token.
 */
export function AdminProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const session = useMemo<AdminSession>(
    () => ({ token, signIn: setToken, signOut: () => setToken(null) }),
    [token],
  );
  return <AdminContext.Provider value={session}>{children}</AdminContext.Provider>;
}

export function useAdmin(): AdminSession {
  const session = useContext(AdminContext);
  if (!session) throw new Error("useAdmin must be used inside AdminProvider");
  return session;
}

/** Returns the token, or sends the reviewer to the login page when there is none. */
export function useRequireAdmin(): string | null {
  const { token } = useAdmin();
  const router = useRouter();
  useEffect(() => {
    if (token === null) router.replace("/admin/login");
  }, [token, router]);
  return token;
}
