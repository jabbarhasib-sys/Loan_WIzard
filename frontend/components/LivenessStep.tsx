"use client";

import { useEffect, useState } from "react";

import { ApiRequestError, api, toApiRequestError } from "@/lib/api";
import type { LivenessChallengeView } from "@/lib/generated/LivenessChallengeView";
import type { LivenessOutcome } from "@/lib/generated/LivenessOutcome";
import { LIVENESS_STEP_LABELS } from "@/lib/labels";

import { ErrorSummary } from "./ErrorSummary";

interface Props {
  applicationId: string;
  alreadyPassed: boolean;
  enabled: boolean;
  onChanged: () => void;
}

function secondsLeft(expiresAt: string): number {
  return Math.max(0, Math.ceil((new Date(expiresAt).getTime() - Date.now()) / 1000));
}

export function LivenessStep({ applicationId, alreadyPassed, enabled, onChanged }: Props) {
  const [challenge, setChallenge] = useState<LivenessChallengeView | null>(null);
  const [remaining, setRemaining] = useState(0);
  const [outcome, setOutcome] = useState<LivenessOutcome | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiRequestError | null>(null);

  useEffect(() => {
    if (!challenge) return;
    setRemaining(secondsLeft(challenge.expires_at));
    const timer = setInterval(() => setRemaining(secondsLeft(challenge.expires_at)), 1000);
    return () => clearInterval(timer);
  }, [challenge]);

  const passed = alreadyPassed || outcome?.status === "passed";
  const closed = passed || outcome?.needs_manual_review === true;
  const expired = challenge !== null && remaining === 0;

  async function begin() {
    setBusy(true);
    setError(null);
    setOutcome(null);
    try {
      setChallenge(await api.issueLivenessChallenge(applicationId));
    } catch (caught) {
      setError(toApiRequestError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function finish() {
    if (!challenge) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.submitLiveness(applicationId, {
        challenge_id: challenge.challenge_id,
        completed_steps: challenge.steps,
      });
      setOutcome(result);
      setChallenge(null);
      onChanged();
    } catch (caught) {
      setError(toApiRequestError(caught));
    } finally {
      setBusy(false);
    }
  }

  if (passed) {
    return (
      <div className="alert alert-success" role="status">
        <p>Liveness check complete.</p>
      </div>
    );
  }

  return (
    <div>
      <p className="notice-inline" role="note">
        {challenge?.notice ??
          "Simulated check. This demo does not analyse your video; it only checks the guided steps."}
      </p>

      {error && <ErrorSummary error={error} />}
      {outcome && (
        <div className="alert alert-error" role="status">
          <p>{outcome.message}</p>
          {outcome.attempts_remaining > 0 && <p>{outcome.attempts_remaining} tries left.</p>}
        </div>
      )}

      {challenge && !expired && (
        <>
          <p>Do these steps in order, then confirm.</p>
          <ol className="steps">
            {challenge.steps.map((step) => (
              <li key={step}>{LIVENESS_STEP_LABELS[step]}</li>
            ))}
          </ol>
          <p className="hint" role="status">
            {remaining} seconds left
          </p>
          <button type="button" className="button" onClick={finish} disabled={busy}>
            I did these steps
          </button>
        </>
      )}

      {expired && (
        <div className="alert alert-warning" role="status">
          <p>That challenge expired. Start a new one.</p>
        </div>
      )}

      {!closed && (!challenge || expired) && (
        <button
          type="button"
          className="button"
          onClick={begin}
          disabled={busy || !enabled}
          aria-describedby={enabled ? undefined : "liveness-locked"}
        >
          {busy
            ? "Starting…"
            : outcome || expired
              ? "Start a new challenge"
              : "Start liveness check"}
        </button>
      )}
      {!enabled && !closed && (
        <p className="hint" id="liveness-locked">
          Give your consent first.
        </p>
      )}
    </div>
  );
}
