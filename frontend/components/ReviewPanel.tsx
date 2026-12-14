"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ApiRequestError, api, toApiRequestError } from "@/lib/api";
import { formatMonths, formatRupees } from "@/lib/format";
import type { ApplicationView } from "@/lib/generated/ApplicationView";
import type { SubmitResponse } from "@/lib/generated/SubmitResponse";
import { EMPLOYMENT_LABELS, FIELD_LABELS } from "@/lib/labels";
import { APPLICANT_STATUS_TEXT, isEditable } from "@/lib/status";

import { StepOrbit3D } from "./3d/StepOrbit3D";
import { Tilt3DCard } from "./3d/Tilt3DCard";
import { DemoNotice } from "./DemoNotice";
import { ErrorSummary } from "./ErrorSummary";

type LoadState =
  | { phase: "loading" }
  | { phase: "failed"; error: ApiRequestError }
  | { phase: "ready"; application: ApplicationView };

interface Row {
  name: string;
  value: string | null;
  emptyText?: string;
  /** True when the row blocks submission. */
  incomplete: boolean;
}

const CONSENT_TEXT = {
  granted: "Given",
  denied: "Declined",
  unclear: "Not confirmed",
  not_captured: "Not done yet",
} as const;

const LIVENESS_TEXT = {
  passed: "Passed (simulated)",
  failed: "Not passed",
  pending: "Not done yet",
} as const;

function detailRows({ fields }: ApplicationView): Row[] {
  const rows: [string, string | null][] = [
    ["full_name", fields.full_name],
    ["employment_type", fields.employment_type ? EMPLOYMENT_LABELS[fields.employment_type] : null],
    ["monthly_income", fields.monthly_income ? formatRupees(fields.monthly_income) : null],
    ["requested_amount", fields.requested_amount ? formatRupees(fields.requested_amount) : null],
    [
      "requested_tenure_months",
      fields.requested_tenure_months ? formatMonths(fields.requested_tenure_months) : null,
    ],
    ["loan_purpose", fields.loan_purpose],
  ];
  return rows.map(([name, value]) => ({ name, value, incomplete: value === null }));
}

function checkRows({ verification, identity }: ApplicationView): Row[] {
  const consent = verification.consent_status;
  const liveness = verification.liveness_status;
  return [
    {
      name: "consent",
      value: consent ? CONSENT_TEXT[consent] : null,
      emptyText: "Not done yet",
      incomplete: verification.missing_steps.includes("consent"),
    },
    {
      name: "liveness",
      value: liveness ? LIVENESS_TEXT[liveness] : null,
      emptyText: "Not done yet",
      incomplete: verification.missing_steps.includes("liveness"),
    },
    {
      name: "identity",
      value: identity ? `PAN ${identity.pan_masked}, Aadhaar ${identity.aadhaar_masked}` : null,
      emptyText: "Not done yet",
      incomplete: verification.missing_steps.includes("identity"),
    },
  ];
}

function Ledger({
  rows,
  label,
  problems,
}: {
  rows: Row[];
  label: string;
  problems: Record<string, string>;
}) {
  return (
    <ul className="ledger" aria-label={label}>
      {rows.map(({ name, value, emptyText, incomplete }) => (
        <li key={name} className={problems[name] ? "ledger-row ledger-invalid" : "ledger-row"}>
          <span className="ledger-label">{FIELD_LABELS[name]}</span>
          <span className="leader" aria-hidden="true" />
          <span className={incomplete ? "ledger-value ledger-missing" : "ledger-value"}>
            {value ?? emptyText ?? "Not provided"}
          </span>
          {problems[name] && <span className="field-error ledger-error">{problems[name]}</span>}
        </li>
      ))}
    </ul>
  );
}

export function ReviewPanel({ applicationId }: { applicationId: string }) {
  const [load, setLoad] = useState<LoadState>({ phase: "loading" });
  const [acknowledged, setAcknowledged] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<ApiRequestError | null>(null);
  const [result, setResult] = useState<SubmitResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getApplication(applicationId)
      .then((application) => {
        if (!cancelled) setLoad({ phase: "ready", application });
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoad({ phase: "failed", error: toApiRequestError(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [applicationId]);

  if (load.phase === "loading") return <p role="status">Loading your application…</p>;
  if (load.phase === "failed") return <ErrorSummary error={load.error} />;

  const { application } = load;
  const submitted = result !== null || !isEditable(application.status);

  async function submit() {
    setSubmitting(true);
    setSubmitError(null);
    try {
      setResult(await api.submitApplication(applicationId, { demo_acknowledged: acknowledged }));
    } catch (caught) {
      setSubmitError(toApiRequestError(caught));
    } finally {
      setSubmitting(false);
    }
  }

  const problems = submitError?.fieldMessages ?? {};
  const missingDetails = application.missing_required_fields;
  const missingSteps = application.verification.missing_steps;

  return (
    <>
      <DemoNotice text={application.notice} />
      <StepOrbit3D applicationId={applicationId} current="review" />
      <Tilt3DCard className="glass-panel" intensity={4}>
        <h1>{submitted ? "Application submitted" : "Review your application"}</h1>

      {submitted && (
        <div className="alert alert-success" role="status">
          <p>{result?.message ?? APPLICANT_STATUS_TEXT[application.status]}</p>
          <ul>
            {(result?.next_steps ?? []).map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ul>
        </div>
      )}

      <Ledger rows={detailRows(application)} label="Application details" problems={problems} />
      <p className="hint">These are details you entered. None of them has been checked.</p>

      <h2 className="ledger-heading">Checks</h2>
      <Ledger rows={checkRows(application)} label="Checks" problems={problems} />

      {submitted ? (
        <Link href="/" className="button button-quiet">
          Start another demo application
        </Link>
      ) : (
        <>
          {submitError && !Object.keys(problems).length && <ErrorSummary error={submitError} />}
          {Object.keys(problems).length > 0 && (
            <div className="alert alert-error" role="alert">
              <p>{submitError?.error.message} Fix the items marked above, then submit again.</p>
            </div>
          )}

          {application.status === "recollecting" && (
            <div className="alert alert-warning" role="status">
              <p>{APPLICANT_STATUS_TEXT.recollecting}</p>
            </div>
          )}
          {missingDetails.length > 0 && (
            <div className="alert alert-warning" role="status">
              <p>
                Add {missingDetails.map((n) => FIELD_LABELS[n]).join(", ")} before you submit.{" "}
                <Link href={`/apply/${applicationId}`}>Edit details</Link>
              </p>
            </div>
          )}
          {missingSteps.length > 0 && (
            <div className="alert alert-warning" role="status">
              <p>
                Complete {missingSteps.map((n) => FIELD_LABELS[n].toLowerCase()).join(" and ")}{" "}
                before you submit.{" "}
                <Link href={`/apply/${applicationId}/verify`}>Open the video check</Link>
              </p>
            </div>
          )}

          <div className={problems.demo_acknowledged ? "field field-invalid" : "field"}>
            <label className="check">
              <input
                type="checkbox"
                checked={acknowledged}
                onChange={(e) => setAcknowledged(e.target.checked)}
                aria-invalid={problems.demo_acknowledged ? true : undefined}
                aria-describedby={problems.demo_acknowledged ? "ack-error" : undefined}
              />
              <span>I used fictional demo details only.</span>
            </label>
            {problems.demo_acknowledged && (
              <p className="field-error" id="ack-error">
                {problems.demo_acknowledged}
              </p>
            )}
          </div>

          <div className="actions">
            <Link href={`/apply/${applicationId}`} className="button button-quiet">
              Edit details
            </Link>
            <Link href={`/apply/${applicationId}/verify`} className="button button-quiet">
              Video check
            </Link>
            <button
              type="button"
              className="button"
              onClick={submit}
              disabled={submitting || !application.can_submit}
            >
              {submitting ? "Submitting…" : "Submit application"}
            </button>
          </div>
        </>
      )}
      </Tilt3DCard>
    </>
  );
}
