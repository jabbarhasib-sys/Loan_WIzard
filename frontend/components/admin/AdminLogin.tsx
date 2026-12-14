"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { adminApi, toApiRequestError } from "@/lib/api";

import { Tilt3DCard } from "../3d/Tilt3DCard";
import { useAdmin } from "./AdminProvider";

export function AdminLogin() {
  const router = useRouter();
  const { signIn } = useAdmin();
  const [token, setToken] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      // Any admin call proves the token; the queue is the cheapest one.
      await adminApi.listCases(token, "manual_review");
      signIn(token);
      setToken("");
      router.push("/admin");
    } catch (caught) {
      const error = toApiRequestError(caught);
      if (error.status === 401) setMessage("That token was not accepted.");
      else if (error.status === 404)
        setMessage(
          "Admin is not enabled on this server. Set LW_ADMIN_TOKEN and restart the backend.",
        );
      else setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Tilt3DCard className="glass-panel narrow" intensity={6}>
      <form onSubmit={submit} noValidate>
        <h1>Reviewer sign-in</h1>
      <p className="lede">
        Demo only. The token is kept in this tab&apos;s memory and is forgotten when you reload.
      </p>
      {message && (
        <div className="alert alert-error" role="alert">
          <p>{message}</p>
        </div>
      )}
      <div className="field">
        <label htmlFor="admin-token">Admin token</label>
        <input
          id="admin-token"
          type="password"
          autoComplete="off"
          value={token}
          onChange={(e) => setToken(e.target.value)}
        />
      </div>
        <button type="submit" className="button" disabled={busy || token === ""}>
          {busy ? "Checking…" : "Sign in"}
        </button>
      </form>
    </Tilt3DCard>
  );
}
