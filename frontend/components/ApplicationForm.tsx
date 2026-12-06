"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { ApiRequestError, api } from "@/lib/api";
import type { ApplicationFieldsUpdate } from "@/lib/generated/ApplicationFieldsUpdate";
import type { ApplicationView } from "@/lib/generated/ApplicationView";
import { EMPLOYMENT_LABELS, EMPLOYMENT_OPTIONS } from "@/lib/labels";
import { isEditable } from "@/lib/status";

import { DemoNotice } from "./DemoNotice";
import { ErrorSummary } from "./ErrorSummary";
import { Field } from "./Field";

interface FormValues {
  full_name: string;
  employment_type: string;
  monthly_income: string;
  requested_amount: string;
  requested_tenure_months: string;
  loan_purpose: string;
}

const toFormValues = (application: ApplicationView): FormValues => ({
  full_name: application.fields.full_name ?? "",
  employment_type: application.fields.employment_type ?? "",
  monthly_income: application.fields.monthly_income ?? "",
  requested_amount: application.fields.requested_amount ?? "",
  requested_tenure_months: application.fields.requested_tenure_months?.toString() ?? "",
  loan_purpose: application.fields.loan_purpose ?? "",
});

// An emptied input means "clear this field" (null), never an empty string.
const orNull = (value: string): string | null => (value.trim() === "" ? null : value.trim());

type LoadState =
  | { phase: "loading" }
  | { phase: "failed"; error: ApiRequestError }
  | { phase: "ready"; application: ApplicationView };

export function ApplicationForm({ applicationId }: { applicationId: string }) {
  const router = useRouter();
  const [load, setLoad] = useState<LoadState>({ phase: "loading" });
  const [values, setValues] = useState<FormValues | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<ApiRequestError | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getApplication(applicationId)
      .then((application) => {
        if (cancelled) return;
        setValues(toFormValues(application));
        setLoad({ phase: "ready", application });
      })
      .catch((error: ApiRequestError) => {
        if (!cancelled) setLoad({ phase: "failed", error });
      });
    return () => {
      cancelled = true;
    };
  }, [applicationId]);

  if (load.phase === "loading") return <p role="status">Loading your application…</p>;
  if (load.phase === "failed") return <ErrorSummary error={load.error} />;
  if (values === null) return null;

  const { application } = load;
  if (!isEditable(application.status)) {
    return (
      <>
        <div className="alert alert-info" role="status">
          <p>This application has been submitted and can no longer be edited.</p>
        </div>
        <Link href={`/apply/${applicationId}/review`}>View the submitted application</Link>
      </>
    );
  }

  const fieldErrors = saveError?.fieldMessages ?? {};
  const set = (name: keyof FormValues) => (value: string) =>
    setValues((current) => (current ? { ...current, [name]: value } : current));

  async function save(event: FormEvent) {
    event.preventDefault();
    if (values === null) return;
    setSaving(true);
    setSaveError(null);
    try {
      await api.updateApplication(applicationId, {
        full_name: orNull(values.full_name),
        employment_type: orNull(
          values.employment_type,
        ) as ApplicationFieldsUpdate["employment_type"],
        monthly_income: orNull(values.monthly_income),
        requested_amount: orNull(values.requested_amount),
        // The number input never yields NaN, so null here can only mean "empty".
        requested_tenure_months:
          values.requested_tenure_months === "" ? null : Number(values.requested_tenure_months),
        loan_purpose: orNull(values.loan_purpose),
      });
      router.push(`/apply/${applicationId}/review`);
    } catch (caught) {
      setSaveError(caught as ApiRequestError);
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} noValidate>
      <DemoNotice text={application.notice} />
      <h1>Your loan details</h1>
      <p className="lede">
        Tell us about you and the loan you want. You can review and change everything before you
        submit.
      </p>

      {saveError && !Object.keys(fieldErrors).length && <ErrorSummary error={saveError} />}
      {Object.keys(fieldErrors).length > 0 && (
        <div className="alert alert-error" role="alert">
          <p>{saveError?.error.message} Fix the highlighted fields and save again.</p>
        </div>
      )}

      <Field id="full_name" label="Full name" error={fieldErrors.full_name}>
        <input
          id="full_name"
          autoComplete="off"
          value={values.full_name}
          onChange={(e) => set("full_name")(e.target.value)}
        />
      </Field>

      <Field id="employment_type" label="Employment type" error={fieldErrors.employment_type}>
        <select
          id="employment_type"
          value={values.employment_type}
          onChange={(e) => set("employment_type")(e.target.value)}
        >
          <option value="">Choose one</option>
          {EMPLOYMENT_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {EMPLOYMENT_LABELS[option]}
            </option>
          ))}
        </select>
      </Field>

      <Field
        id="monthly_income"
        label="Monthly income (₹)"
        hint="Take-home income per month, before loan repayments."
        error={fieldErrors.monthly_income}
      >
        <input
          id="monthly_income"
          inputMode="decimal"
          autoComplete="off"
          value={values.monthly_income}
          onChange={(e) => set("monthly_income")(e.target.value)}
        />
      </Field>

      <Field id="requested_amount" label="Loan amount (₹)" error={fieldErrors.requested_amount}>
        <input
          id="requested_amount"
          inputMode="decimal"
          autoComplete="off"
          value={values.requested_amount}
          onChange={(e) => set("requested_amount")(e.target.value)}
        />
      </Field>

      <Field
        id="requested_tenure_months"
        label="Repayment period (months)"
        error={fieldErrors.requested_tenure_months}
      >
        <input
          id="requested_tenure_months"
          type="number"
          min={1}
          max={120}
          step={1}
          value={values.requested_tenure_months}
          onChange={(e) => set("requested_tenure_months")(e.target.value)}
        />
      </Field>

      <Field id="loan_purpose" label="What is the loan for?" error={fieldErrors.loan_purpose}>
        <input
          id="loan_purpose"
          autoComplete="off"
          value={values.loan_purpose}
          onChange={(e) => set("loan_purpose")(e.target.value)}
        />
      </Field>

      <button type="submit" className="button" disabled={saving}>
        {saving ? "Saving…" : "Save and review"}
      </button>
    </form>
  );
}
