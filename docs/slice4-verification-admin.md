# Slice 4: simulated verification and reviewer queue

At submit, the system now turns what the applicant *claimed* into *verified facts* using
**simulated** providers, runs the eligibility rules, and opens a case for a human reviewer.
The rules give a **recommendation**. Only a person approves, rejects or sends a case back.

## Real and simulated

| Part | Status |
|---|---|
| Rules engine, reason codes, fail-closed on missing data | Real |
| Synthetic-only intake that keeps masked numbers, never full ones | Real |
| Submission pipeline, review queue, reviewer decisions, audit record | Real |
| Admin token check (constant-time), admin off by default | Real |
| Reviewer invariants (no approving fraud, KYC, consent or hard failures) | Real |
| PAN and Aadhaar checks, face match, spoof signal | **Simulated** |
| Bureau score and obligations, bank-statement income | **Simulated** |
| Location and device-risk signals | **Simulated** |
| Reviewer identity | **Not real.** The reviewer types an ID; there is one shared token, no accounts |

Every provider result says `provider: "simulated"`, and the screens say so.

## How the simulation is steered

You cannot get a real person's data, so the **fifth character of a synthetic PAN** picks a
scenario. A PAN looks like `TSTP` + letter + 4 digits + letter, for example `TSTPC1234X`.
Aadhaar must be 12 digits starting with **0 or 1** (real numbers never do), so a real number
is rejected. The 4 digits seed small variations (scores, obligations) deterministically.

| Letter | Scenario | Recommendation | Why |
|---|---|---|---|
| C | Clean | pass | All checks agree |
| N | Name mismatch | review | `PAN_NAME_MISMATCH` |
| L | Low bureau score | reject | `BUREAU_SCORE_BELOW_MIN` (hard) |
| M | Income mismatch | review | `INCOME_MISMATCH` (bank income 40% lower) |
| S | Spoof signal | reject | `FRAUD_SPOOF_DETECTED` (hard, not overridable) |
| T | Thin file | review | No bureau record: `DATA_MISSING` |
| G | Location mismatch | review | `GEO_MISMATCH` |
| D | Risky device | review | `DEVICE_RISK_ELEVATED` |
| B | Blocked device | reject | `FRAUD_DEVICE_BLOCKED` (hard, not overridable) |
| F | Face mismatch | reject | `KYC_FAILED` (hard, not overridable) |
| R | Inconclusive face match | collect again | `KYC_INCOMPLETE`: applicant redoes identity |

"Recommendation" is the rules' output only. Even a recommended rejection waits for a person.

## Application states

```
in_progress ──submit──▶ manual_review ──approve──▶ approved_for_offer
     ▲  │                     │ ├──────reject────▶ rejected
     │  └─ collect again      │ └──send back────▶ recollecting ──submit──▶ manual_review
     │     (stays here, 422)  
     └───────── edit ─────────┘ (only in_progress and recollecting can be edited)
```

- A *collect again* outcome (scenario R) keeps the application editable and tells the
  applicant which step to repeat, without revealing why.
- After a decision the application is read-only, except `recollecting`.
- A reviewer decision is **single use** (`409 case_already_decided`).

## What each side sees

| Applicant | Reviewer |
|---|---|
| Identity step with masked confirmation | Queue with recommendation badge and reason codes |
| "Submitted for review. No decision has been made." | Claimed vs verified table with match / mismatch / not verified |
| After a decision: approved, closed, or sent back | Failed rules in plain words, the five simulated checks, timeline |
| Never sees fraud signals or reason codes | Versions and input hash for replay, then the decision form |
| | Red banner and disabled Approve when a failure cannot be overridden |

## Data flow at submit

1. `OnboardingService.submit` checks details, consent, liveness and identity are present.
2. `SubmissionPipeline` builds a `SyntheticSubject` from the claims and the masked identity.
   If the inputs hash matches the last run, the stored result is reused (idempotent).
3. `VerificationToolset` calls the five providers and builds `VerifiedFacts`. It never copies
   a claim into a fact; a provider that cannot answer leaves the fact empty.
4. `RulesEngine.evaluate_eligibility` runs on the facts. The `StageResult` is stored.
5. By outcome: *pass*, *review* and *reject* open a `ManualReviewCase` and set `manual_review`;
   *collect again* stays editable and returns a 422 naming the step.
6. A reviewer decides through `/admin`; the decision is written to `audit_log` with
   `reviewer_id`, `override_reason`, the versions and the input hash.

## Endpoints

| Method | Path | Success | Notable errors |
|---|---|---|---|
| PUT | `/applications/{id}/identity` | 200 | 422 real-looking or malformed numbers; 409 locked |
| POST | `/applications/{id}/submit` | 200 | 422 incomplete, or `recollect` for a step to repeat |
| GET | `/admin/cases?status=` | 200 | 401 wrong token; 404 when admin is off |
| GET | `/admin/cases/{case_id}` | 200 | 404 `case_not_found` |
| POST | `/admin/cases/{case_id}/decision` | 200 | 409 `non_overridable_failures`, `case_already_decided`; 422 reason missing |

## File by file

**Backend** (`backend/src/loan_wizard/`)

| File | What it does |
|---|---|
| `schemas/identity.py` | Synthetic PAN and Aadhaar rules, scenario letters, the masked claim kept in storage |
| `schemas/checks.py` | The stored record of a verification run |
| `schemas/admin.py` | Queue, case detail and decision contracts |
| `schemas/state.py` | Adds `identity`, `verification`, `audit_log` to the graph state |
| `verification/simulated.py` | Provider interfaces and the five deterministic simulated providers |
| `verification/toolset.py` | The only place `VerifiedFacts` are built |
| `verification/names.py` | Strict name matching (a documented limitation, see below) |
| `verification/service.py` | Adds the identity intake use case |
| `onboarding/pipeline.py` | Verify, run the rules, route the case; applicant-safe messages |
| `onboarding/service.py` | Submit now calls the pipeline; identity joins the required steps |
| `onboarding/guards.py` | `EDITABLE_STATUSES`: the one place that decides what can change |
| `review/service.py` | Queue, case detail, decisions and the audit record |
| `review/comparison.py` | Builds the claimed-vs-verified table |
| `api/admin.py`, `api/deps.py` | Admin routes and the token check |
| `config.py`, `api/main.py` | `LW_ADMIN_TOKEN` and the wiring |

**Frontend** (`frontend/`)

| File | What it does |
|---|---|
| `app/(applicant)/`, `app/admin/` | Route groups: narrow applicant pages, wide reviewer pages (URLs unchanged) |
| `components/IdentityStep.tsx` | Synthetic identity form with the scenario table |
| `components/admin/AdminProvider.tsx` | Holds the token in memory only |
| `components/admin/AdminLogin.tsx`, `AdminQueue.tsx`, `CaseDetailView.tsx` | Sign-in, queue, case detail and decision form |
| `lib/status.ts` | Status labels and the editable-state helper |
| `lib/api.ts` | `adminApi` sends the token per request |

## Concepts, for the agentic-AI learner

- **Tools.** In agent systems a model calls *tools*: functions that fetch facts. The
  verification toolset is a set of tools. Here deterministic code calls them; in a later
  slice an agent may request them, but the results still pass through the same typed
  interfaces and the same rules.
- **Claims versus facts.** Anything the applicant says (or an LLM extracts) is untrusted
  input. Only tool results become facts. That separation is what stops a persuasive
  conversation from changing a lending decision.
- **Recommendation versus decision.** The rules recommend and the system routes. A person
  decides. The model never approves.
- **Idempotency.** Running verification twice on the same inputs gives the same answer and
  does not duplicate work, so retries are safe.
- **Replayability.** The rules version, tool versions, bureau snapshot, consent script
  version and input hash are stored so a decision can be reproduced later.

## Changes to earlier slices

- Submitting now needs identity details in addition to the six fields, consent and liveness.
- A successful submit leaves the application in `manual_review` (the old `submitted` status
  is removed). The response says no decision has been made.
- `ApplicationStatus` gains `approved_for_offer`. `recollecting` is now used and editable.
- `ApplicationView` gains `identity`. `GraphState` gains `identity`, `verification`,
  `audit_log`. The input snapshot hash now includes the identity claim.
- Applicant routes still expose no decision. The only decision route is the reviewer's, and
  it needs the admin token (the earlier OpenAPI test now checks non-admin paths).

## Run it

```bash
make check                              # lint, 400 backend tests, frontend typecheck
cd frontend && npm install && npm run build
export LW_ADMIN_TOKEN=$(python -c "import secrets; print(secrets.token_urlsafe(24))")
cd backend && uvicorn loan_wizard.api.main:app --reload     # terminal 1
cd frontend && npm run dev                                   # terminal 2
```

With Docker, put `LW_ADMIN_TOKEN=...` in `.env` and run `docker compose up --build`.
After a model change: `make types`, then commit `shared/schemas` and `frontend/lib/generated`.

## Checks to perform by hand

1. Without `LW_ADMIN_TOKEN`, open `/admin/login` and sign in with anything: "Admin is not enabled".
2. With it set, sign in with a wrong token, then the right one.
3. Complete an applicant journey with PAN `TSTPC1234X`, Aadhaar `1122 3344 5566`, submit, and
   see the case in the queue as "Rules recommend: pass".
4. Repeat with `TSTPS1234X` (spoof): the case shows a red banner and Approve is disabled.
5. Repeat with `TSTPG1234X` (location mismatch): approve with a one-line reason and confirm
   the applicant's review page now says it was approved.
6. Repeat with `TSTPR1234X`: Submit tells you to redo the identity step. Change the PAN to
   `TSTPC1234X`, save, submit again.
7. Try a real-looking PAN (`ABCDE1234F`): rejected, and the message does not show your input.
8. Reload an admin page: you are signed out (the token lives only in memory).
9. Decide a case twice from two tabs: the second says it was already decided.

## Safety notes

- Synthetic data only. Real-looking PANs and Aadhaar numbers are rejected, full numbers are
  never stored, logged or returned, and rejected values are not echoed (including in
  Pydantic error text).
- One shared admin token with no accounts is for a demo. Reviewer IDs are self-declared.
  Real use needs authentication, per-reviewer accounts and an immutable audit store.
- The admin token is compared in constant time and must be at least 16 characters.
- Name matching is strict: "Mohammed" and "Mohd" do not match. A later slice adds fuzzy
  matching, and anything unsure still goes to a person.
- Storage is in memory and lost on restart.

## Not in this slice

Real KYC, bureau, OCR or liveness vision; pricing; the ML risk model; the LangGraph graph
and LLM nodes; authentication; Postgres; offers.
