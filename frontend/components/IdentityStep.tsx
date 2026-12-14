"use client";

import { type FormEvent, useState } from "react";

import { ApiRequestError, api, toApiRequestError } from "@/lib/api";
import type { ApplicationView } from "@/lib/generated/ApplicationView";
import { SCENARIOS } from "@/lib/status";

import { ErrorSummary } from "./ErrorSummary";
import { Field } from "./Field";

// "AS" is deliberately outside the demo's serviceable states, to show a hard rule.
const STATE_CODES = ["KA", "MH", "DL", "TN", "TG", "KL", "GJ", "WB", "UP", "RJ", "AS"];

interface Props {
  applicationId: string;
  identity: ApplicationView["identity"];
  onChanged: () => void;
}

export function IdentityStep({ applicationId, identity, onChanged }: Props) {
  const [editing, setEditing] = useState(identity === null);
  const [pan, setPan] = useState("");
  const [aadhaar, setAadhaar] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [region, setRegion] = useState("KA");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiRequestError | null>(null);

  const fieldErrors = error?.fieldMessages ?? {};

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.submitIdentity(applicationId, {
        pan,
        aadhaar,
        date_of_birth: dateOfBirth,
        region,
      });
      // The full numbers leave this component's state as soon as they are sent.
      setPan("");
      setAadhaar("");
      setEditing(false);
      onChanged();
    } catch (caught) {
      setError(toApiRequestError(caught));
    } finally {
      setBusy(false);
    }
  }

  if (identity && !editing) {
    return (
      <div className="alert alert-success" role="status">
        <p>
          Identity details saved: PAN {identity.pan_masked}, Aadhaar {identity.aadhaar_masked}.
          Checked by a simulated provider.
        </p>
        <button type="button" className="button button-quiet" onClick={() => setEditing(true)}>
          Change identity details
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={save} noValidate>
      <p className="notice-inline" role="note">
        Synthetic demo. Use only the test values below. Never enter a real PAN or Aadhaar number.
        Only masked forms are kept.
      </p>

      <details className="scenarios">
        <summary>Test values and demo scenarios</summary>
        <p>
          PAN: <code>TSTP</code> + a scenario letter + 4 digits + a letter, for example{" "}
          <code>TSTPC1234X</code>. Aadhaar: 12 digits starting with 0 or 1, for example{" "}
          <code>1122 3344 5566</code>. The scenario letter decides what the simulated checks return.
        </p>
        <table className="table">
          <caption className="visually-hidden">Scenario letters</caption>
          <thead>
            <tr>
              <th scope="col">Letter</th>
              <th scope="col">Scenario</th>
              <th scope="col">What happens</th>
            </tr>
          </thead>
          <tbody>
            {SCENARIOS.map((scenario) => (
              <tr key={scenario.letter}>
                <th scope="row">
                  <code>{scenario.letter}</code>
                </th>
                <td>{scenario.name}</td>
                <td>{scenario.result}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>

      {error && !Object.keys(fieldErrors).length && <ErrorSummary error={error} />}

      <Field id="pan" label="PAN (synthetic)" error={fieldErrors.pan}>
        <input
          id="pan"
          autoComplete="off"
          spellCheck={false}
          placeholder="TSTPC1234X"
          value={pan}
          onChange={(e) => setPan(e.target.value)}
        />
      </Field>
      <Field id="aadhaar" label="Aadhaar (synthetic)" error={fieldErrors.aadhaar}>
        <input
          id="aadhaar"
          inputMode="numeric"
          autoComplete="off"
          placeholder="1122 3344 5566"
          value={aadhaar}
          onChange={(e) => setAadhaar(e.target.value)}
        />
      </Field>
      <Field id="date_of_birth" label="Date of birth" error={fieldErrors.date_of_birth}>
        <input
          id="date_of_birth"
          type="date"
          value={dateOfBirth}
          onChange={(e) => setDateOfBirth(e.target.value)}
        />
      </Field>
      <Field id="region" label="State" error={fieldErrors.region}>
        <select id="region" value={region} onChange={(e) => setRegion(e.target.value)}>
          {STATE_CODES.map((code) => (
            <option key={code} value={code}>
              {code}
            </option>
          ))}
        </select>
      </Field>

      <button type="submit" className="button" disabled={busy}>
        {busy ? "Saving…" : "Save identity details"}
      </button>
    </form>
  );
}
