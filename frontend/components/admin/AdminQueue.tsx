"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { adminApi, toApiRequestError } from "@/lib/api";
import type { CaseList } from "@/lib/generated/CaseList";
import { QUEUE_FILTERS, type QueueFilter } from "@/lib/status";

import { Tilt3DCard } from "../3d/Tilt3DCard";
import { OutcomeBadge, StatusBadge } from "./Badge";
import { useAdmin, useRequireAdmin } from "./AdminProvider";

type LoadState =
  | { phase: "loading" }
  | { phase: "failed"; message: string }
  | { phase: "ready"; list: CaseList };

export function AdminQueue() {
  const token = useRequireAdmin();
  const { signOut } = useAdmin();
  const router = useRouter();
  const [filter, setFilter] = useState<QueueFilter>("manual_review");
  const [load, setLoad] = useState<LoadState>({ phase: "loading" });

  useEffect(() => {
    if (token === null) return;
    let cancelled = false;
    setLoad({ phase: "loading" });
    adminApi
      .listCases(token, filter)
      .then((list) => !cancelled && setLoad({ phase: "ready", list }))
      .catch((caught: unknown) => {
        if (cancelled) return;
        const err = toApiRequestError(caught);
        if (err.status === 401) {
          signOut();
          router.replace("/admin/login");
        } else {
          setLoad({ phase: "failed", message: err.message });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token, filter, signOut, router]);

  if (token === null) return null;

  return (
    <>
      <div className="admin-bar">
        <h1>Review queue</h1>
        <button type="button" className="button button-quiet" onClick={signOut}>
          Sign out
        </button>
      </div>
      <p className="notice" role="note">
        Synthetic demo. Every check is simulated. The rules recommend; only a person decides.
      </p>

      <div className="field filter">
        <label htmlFor="queue-filter">Show</label>
        <select
          id="queue-filter"
          value={filter}
          onChange={(e) => setFilter(e.target.value as QueueFilter)}
        >
          {QUEUE_FILTERS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      {load.phase === "ready" && (
        <div className="admin-metrics">
          <Tilt3DCard className="glass-panel metric-card" intensity={6}>
            <span>Visible cases</span>
            <strong>{load.list.cases.length}</strong>
          </Tilt3DCard>
          <Tilt3DCard className="glass-panel metric-card" intensity={6}>
            <span>Hard / Non-overridable</span>
            <strong>
              {load.list.cases.filter((c) => c.non_overridable_reason_codes.length > 0).length}
            </strong>
          </Tilt3DCard>
          <Tilt3DCard className="glass-panel metric-card" intensity={6}>
            <span>Overridable review</span>
            <strong>
              {load.list.cases.filter((c) => c.non_overridable_reason_codes.length === 0).length}
            </strong>
          </Tilt3DCard>
        </div>
      )}

      {load.phase === "loading" && <p role="status">Loading cases…</p>}
      {load.phase === "failed" && (
        <div className="alert alert-error" role="alert">
          <p>{load.message}</p>
        </div>
      )}
      {load.phase === "ready" && load.list.cases.length === 0 && (
        <p role="status">No cases here.</p>
      )}
      {load.phase === "ready" && load.list.cases.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <caption className="visually-hidden">Cases</caption>
            <thead>
              <tr>
                <th scope="col">Applicant</th>
                <th scope="col">Recommendation</th>
                <th scope="col">Reason codes</th>
                <th scope="col">Status</th>
                <th scope="col">Opened</th>
                <th scope="col">
                  <span className="visually-hidden">Open</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {load.list.cases.map((item) => (
                <tr key={item.case_id}>
                  <th scope="row">{item.applicant_name ?? "Unnamed"}</th>
                  <td>
                    <OutcomeBadge outcome={item.recommendation} />
                  </td>
                  <td>
                    {item.reason_codes.length ? (
                      item.reason_codes.map((code) => (
                        <code
                          key={code}
                          className={
                            item.non_overridable_reason_codes.includes(code) ? "code-hard" : ""
                          }
                        >
                          {code}
                        </code>
                      ))
                    ) : (
                      <span className="hint">None</span>
                    )}
                  </td>
                  <td>
                    <StatusBadge status={item.status} />
                  </td>
                  <td>{new Date(item.opened_at).toLocaleString()}</td>
                  <td>
                    <Link href={`/admin/cases/${item.case_id}`}>Open case</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
