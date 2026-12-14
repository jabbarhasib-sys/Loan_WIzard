"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ApiRequestError, api, toApiRequestError } from "@/lib/api";
import type { ApplicationView } from "@/lib/generated/ApplicationView";
import { isEditable } from "@/lib/status";

import { StepOrbit3D } from "./3d/StepOrbit3D";
import { Tilt3DCard } from "./3d/Tilt3DCard";

import { ConsentStep } from "./ConsentStep";
import { DemoNotice } from "./DemoNotice";
import { ErrorSummary } from "./ErrorSummary";
import { IdentityStep } from "./IdentityStep";
import { LivenessStep } from "./LivenessStep";
import { VideoPanel } from "./VideoPanel";

type LoadState =
  | { phase: "loading" }
  | { phase: "failed"; error: ApiRequestError }
  | { phase: "ready"; application: ApplicationView };

export function VerificationFlow({ applicationId }: { applicationId: string }) {
  const [load, setLoad] = useState<LoadState>({ phase: "loading" });

  const refresh = useCallback(async () => {
    try {
      setLoad({ phase: "ready", application: await api.getApplication(applicationId) });
    } catch (caught) {
      setLoad({ phase: "failed", error: toApiRequestError(caught) });
    }
  }, [applicationId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  if (load.phase === "loading") return <p role="status">Loading your application…</p>;
  if (load.phase === "failed") return <ErrorSummary error={load.error} />;

  const { application } = load;
  if (!isEditable(application.status)) {
    return (
      <>
        <div className="alert alert-info" role="status">
          <p>This application has been submitted, so the checks can no longer change.</p>
        </div>
        <Link href={`/apply/${applicationId}/review`}>View the submitted application</Link>
      </>
    );
  }

  const { verification } = application;
  const consentGranted = verification.consent_status === "granted";
  const livenessPassed = verification.liveness_status === "passed";
  const complete = verification.missing_steps.length === 0;

  return (
    <>
      <DemoNotice text={application.notice} />
      <StepOrbit3D applicationId={applicationId} current="verify" />
      <h1>Video check</h1>
      <p className="lede">
        Confirm your consent, follow a few on-screen steps, then enter synthetic identity details.
        Camera and microphone are optional in this demo.
      </p>

      <Tilt3DCard className="step" intensity={4}>
        <section aria-labelledby="step-camera">
          <h2 id="step-camera">1. Camera and microphone (optional)</h2>
          <VideoPanel applicationId={applicationId} />
        </section>
      </Tilt3DCard>

      <Tilt3DCard className="step" intensity={4}>
        <section aria-labelledby="step-consent">
          <h2 id="step-consent">2. Consent</h2>
          <ConsentStep
            applicationId={applicationId}
            alreadyGranted={consentGranted}
            onChanged={refresh}
          />
        </section>
      </Tilt3DCard>

      <Tilt3DCard className="step" intensity={4}>
        <section aria-labelledby="step-liveness">
          <h2 id="step-liveness">3. Liveness check</h2>
          <LivenessStep
            applicationId={applicationId}
            alreadyPassed={livenessPassed}
            enabled={consentGranted}
            onChanged={refresh}
          />
        </section>
      </Tilt3DCard>

      <Tilt3DCard className="step" intensity={4}>
        <section aria-labelledby="step-identity">
          <h2 id="step-identity">4. Identity details</h2>
          <IdentityStep
            applicationId={applicationId}
            identity={application.identity}
            onChanged={refresh}
          />
        </section>
      </Tilt3DCard>

      <div className="actions">
        <Link
          href={`/apply/${applicationId}/review`}
          className={complete ? "button" : "button button-quiet"}
        >
          {complete ? "Continue to review" : "Back to review"}
        </Link>
      </div>
    </>
  );
}
