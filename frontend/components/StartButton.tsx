"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { ApiRequestError, api, toApiRequestError } from "@/lib/api";

import { ErrorSummary } from "./ErrorSummary";

export function StartButton() {
  const router = useRouter();
  // One key per page view: a double click replays the same draft instead of making two.
  const idempotencyKey = useRef(crypto.randomUUID());
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<ApiRequestError | null>(null);

  async function start() {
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

  return (
    <>
      {error && <ErrorSummary error={error} />}
      <button type="button" className="button" onClick={start} disabled={starting}>
        {starting ? "Starting…" : "Start demo application"}
      </button>
    </>
  );
}
