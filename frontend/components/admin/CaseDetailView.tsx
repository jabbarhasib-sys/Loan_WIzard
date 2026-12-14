"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useState } from "react";

import { ApiRequestError, adminApi, toApiRequestError } from "@/lib/api";
import type { CaseDetail } from "@/lib/generated/CaseDetail";
import type { DecisionRequest } from "@/lib/generated/DecisionRequest";

import { Tilt3DCard } from "../3d/Tilt3DCard";
import { useAdmin, useRequireAdmin } from "./AdminProvider";
import { OutcomeBadge, StatusBadge } from "./Badge";

const MATCH_LABEL = { match: "Match", mismatch: "Mismatch", unverified: "Not verified" } as const;
const MATCH_MARK = { match: "✓", mismatch: "✕", unverified: "–" } as const;

type Decision = DecisionRequest["decision"];

export function CaseDetailView({ caseId }: { caseId: string }) {
  const token = useRequireAdmin();
  const { signOut } = useAdmin();
  const router = useRouter();
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const handleFailure = useCallback(
    (error: ApiRequestError): string => {
      if (error.status === 401) {
        signOut();
        router.replace("/admin/login");
      }
      return error.message;
    },
    [signOut, router],
  );

  useEffect(() => {
    if (token === null) return;
    let cancelled = false;
    adminApi
      .getCase(token, caseId)
      .then((loaded) => !cancelled && setDetail(loaded))
      .catch((caught: unknown) => !cancelled && setLoadError(handleFailure(toApiRequestError(caught))));
    return () => {
      cancelled = true;
    };
  }, [token, caseId, handleFailure]);

  if (token === null) return null;
  if (loadError) {
    return (
      <>
        <div className="alert alert-error" role="alert">
          <p>{loadError}</p>
        </div>
        <Link href="/admin">Back to the queue</Link>
      </>
    );
  }
  if (detail === null) return <p role="status">Loading case…</p>;

  const failedRules = detail.rules.filter((r) => r.status !== "passed");
  const passedRules = detail.rules.filter((r) => r.status === "passed");
  const pending = detail.review.status === "pending";

  return (
    <>
      <p>
        <Link href="/admin">← Back to the queue</Link>
      </p>
      <div className="admin-bar">
        <h1>Case {detail.case_id}</h1>
        <div className="badges">
          <OutcomeBadge outcome={detail.recommendation} />
          <StatusBadge status={detail.status} />
        </div>
      </div>
      <p className="notice" role="note">
        {detail.notice}
      </p>

      {detail.non_overridable_reason_codes.length > 0 && (
        <div className="alert alert-error" role="alert">
          <p>
            <strong>A reviewer cannot approve this case.</strong> These failures cannot be
            overridden: {detail.non_overridable_reason_codes.join(", ")}. You can reject it or send
            it back to the applicant.
          </p>
        </div>
      )}

      <Tilt3DCard className="block" intensity={3}>
        <section aria-labelledby="h-claims">
          <h2 id="h-claims">Claims against verified facts</h2>
        <div className="table-wrap">
          <table className="table">
            <caption className="visually-hidden">Claimed and verified values</caption>
            <thead>
              <tr>
                <th scope="col">Item</th>
                <th scope="col">Applicant claimed</th>
                <th scope="col">Verified (simulated)</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {detail.comparison.map((row) => (
                <tr key={row.field}>
                  <th scope="row">{row.label}</th>
                  <td>{row.claimed ?? "Not provided"}</td>
                  <td>{row.verified ?? "Not verified"}</td>
                  <td>
                    <span className={`chip chip-${row.match}`}>
                      <span aria-hidden="true">{MATCH_MARK[row.match]}</span>{" "}
                      {MATCH_LABEL[row.match]}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </section>
      </Tilt3DCard>

      <section aria-labelledby="h-rules" className="block">
        <h2 id="h-rules">Policy rules</h2>
        {failedRules.length === 0 ? (
          <p>Every eligibility rule passed.</p>
        ) : (
          <ul className="rules">
            {failedRules.map((rule) => (
              <li key={rule.rule_id}>
                <code>{rule.rule_id}</code> <strong>{rule.reason_code}</strong>{" "}
                <span className="hint">({rule.severity})</span>
                <br />
                {rule.description}
                {rule.missing_fields.length > 0 && (
                  <span className="hint"> Missing: {rule.missing_fields.join(", ")}</span>
                )}
              </li>
            ))}
          </ul>
        )}
        <details>
          <summary>{passedRules.length} rules passed</summary>
          <ul className="rules">
            {passedRules.map((rule) => (
              <li key={rule.rule_id}>
                <code>{rule.rule_id}</code> {rule.description}
              </li>
            ))}
          </ul>
        </details>
      </section>

      <section aria-labelledby="h-providers" className="block">
        <h2 id="h-providers">Simulated checks</h2>
        <div className="table-wrap">
          <table className="table">
            <caption className="visually-hidden">Provider results</caption>
            <thead>
              <tr>
                <th scope="col">Check</th>
                <th scope="col">Result</th>
                <th scope="col">Provider</th>
              </tr>
            </thead>
            <tbody>
              {detail.providers.map((provider) => (
                <tr key={provider.name}>
                  <th scope="row">{provider.name}</th>
                  <td>
                    {Object.entries(provider.summary).map(([key, value]) => (
                      <div key={key}>
                        <span className="hint">{key.replace(/_/g, " ")}:</span> {value}
                      </div>
                    ))}
                  </td>
                  <td>
                    {provider.provider} <span className="hint">{provider.version}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="h-decision" className="block">
        <h2 id="h-decision">Decision</h2>
        {pending ? (
          <DecisionForm
            caseId={caseId}
            canApprove={detail.can_approve}
            token={token}
            onDecided={setDetail}
            onFailure={handleFailure}
          />
        ) : (
          <div className="alert alert-info" role="status">
            <p>
              Decided by <strong>{detail.review.reviewer_id}</strong>: {detail.review.decision}.
              {detail.review.override_reason && <> Reason: {detail.review.override_reason}</>}
            </p>
          </div>
        )}
      </section>

      <section aria-labelledby="h-timeline" className="block">
        <h2 id="h-timeline">Timeline</h2>
        <ol className="timeline">
          {detail.timeline.map((event, index) => (
            <li key={`${event.at}-${index}`}>
              <time dateTime={event.at}>{new Date(event.at).toLocaleString()}</time>{" "}
              <code>{event.component}</code> {event.event.replace(/_/g, " ")}
              {event.reason_codes.length > 0 && (
                <span className="hint"> ({event.reason_codes.join(", ")})</span>
              )}
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="h-versions" className="block">
        <h2 id="h-versions">Versions for replay</h2>
        <dl className="kv">
          <dt>Input snapshot hash</dt>
          <dd>
            <code>{detail.input_snapshot_hash}</code>
          </dd>
          <dt>Rules</dt>
          <dd>{detail.versions.rules_version ?? "n/a"}</dd>
          <dt>Consent script</dt>
          <dd>{detail.versions.consent_script_version ?? "n/a"}</dd>
          <dt>Bureau snapshot</dt>
          <dd>{detail.versions.bureau_mock_snapshot_id ?? "n/a"}</dd>
          {Object.entries(detail.versions.kyc_tool_versions ?? {}).map(([name, version]) => (
            <div key={name} className="kv-row">
              <dt>{name.replace(/_/g, " ")} tool</dt>
              <dd>{version}</dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  );
}

function DecisionForm(props: {
  caseId: string;
  canApprove: boolean;
  token: string;
  onDecided: (detail: CaseDetail) => void;
  onFailure: (error: ApiRequestError) => string;
}) {
  const { caseId, canApprove, token, onDecided, onFailure } = props;
  const [reviewerId, setReviewerId] = useState("");
  const [decision, setDecision] = useState<Decision>(canApprove ? "approve" : "reject");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiRequestError | null>(null);
  const fieldErrors = error?.fieldMessages ?? {};

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body: DecisionRequest = {
        reviewer_id: reviewerId,
        decision,
        override_reason: reason.trim() === "" ? null : reason,
      };
      onDecided(await adminApi.decide(token, caseId, body));
    } catch (caught) {
      const failure = toApiRequestError(caught);
      onFailure(failure);
      setError(failure);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      {error && (
        <div className="alert alert-error" role="alert">
          <p>{error.error.message}</p>
        </div>
      )}

      <div className={fieldErrors.reviewer_id ? "field field-invalid" : "field"}>
        <label htmlFor="reviewer-id">Your reviewer ID</label>
        <p className="hint">Lowercase letters, digits, dots, hyphens or underscores.</p>
        <input
          id="reviewer-id"
          autoComplete="off"
          value={reviewerId}
          onChange={(e) => setReviewerId(e.target.value)}
          aria-invalid={fieldErrors.reviewer_id ? true : undefined}
        />
        {fieldErrors.reviewer_id && <p className="field-error">{fieldErrors.reviewer_id}</p>}
      </div>

      <fieldset className="choices">
        <legend>Decision</legend>
        <label className="check">
          <input
            type="radio"
            name="decision"
            value="approve"
            checked={decision === "approve"}
            disabled={!canApprove}
            onChange={() => setDecision("approve")}
          />
          <span>Approve for an offer{!canApprove && " (not allowed for this case)"}</span>
        </label>
        <label className="check">
          <input
            type="radio"
            name="decision"
            value="reject"
            checked={decision === "reject"}
            onChange={() => setDecision("reject")}
          />
          <span>Reject</span>
        </label>
        <label className="check">
          <input
            type="radio"
            name="decision"
            value="recollect"
            checked={decision === "recollect"}
            onChange={() => setDecision("recollect")}
          />
          <span>Send back to the applicant</span>
        </label>
      </fieldset>

      <div className={fieldErrors.override_reason ? "field field-invalid" : "field"}>
        <label htmlFor="reason">
          Reason {decision === "approve" ? "(required, at least 10 characters)" : "(optional)"}
        </label>
        <textarea
          id="reason"
          rows={3}
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          aria-invalid={fieldErrors.override_reason ? true : undefined}
        />
        {fieldErrors.override_reason && (
          <p className="field-error">{fieldErrors.override_reason}</p>
        )}
      </div>

      <button type="submit" className="button" disabled={busy || reviewerId === ""}>
        {busy ? "Recording…" : "Record decision"}
      </button>
      <p className="hint">A decision can be recorded once and is written to the audit log.</p>
    </form>
  );
}
