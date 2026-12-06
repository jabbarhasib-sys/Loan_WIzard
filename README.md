# Loan Wizard

A deterministic lending workflow powered by specialist AI agents, ML risk scoring,
policy rules, video onboarding, KYC verification and auditable consent.

> Portfolio project inspired by Indian digital-lending and V-CIP workflows. It is a
> mock, not a regulated lending or official KYC product.

## Decision stack

1. Verified facts
2. KYC / liveness outputs
3. Deterministic policy rules
4. ML risk score (`risk_pd`)
5. LLM explanation and summary

The LLM never approves, prices or negotiates numbers.

## Layout

```
backend/src/loan_wizard/
  schemas/   graph state, component outputs, audit record (the shared contract)
  rules/     two-pass YAML rules engine (+ policies/rules_v1.yaml)
  onboarding/ borrower onboarding use cases and storage interface (Slice 2)
  verification/ consent, video session, liveness (Slice 3); simulated providers and toolset (Slice 4)
  review/    reviewer queue and decisions (Slice 4)
  api/       FastAPI app: health, policy version, /applications
  contracts.py models shared with the frontend
  hashing.py canonical JSON + sha256 for versions and input snapshots
frontend/    Next.js screens: applicant (start, form, video check, review) and reviewer (/admin)
shared/      JSON Schemas exported from the Pydantic models
docs/        slice write-ups: slice2-onboarding.md, slice3-voice-video.md, slice4-verification-admin.md
```

## Run

```bash
cp .env.example .env
make install && make test      # local
docker compose up --build      # postgres, redis, backend :8000, frontend :3000
make types                     # regenerate shared/schemas and frontend/lib/generated
make check                     # lint + backend tests + frontend typecheck
```

## Rules engine

Rules are data. Each states a requirement; when it does not hold the rule fails with
its `reason_code` and `severity`.

| severity  | outcome         | reviewer may override |
|-----------|-----------------|-----------------------|
| hard      | `reject`        | no                    |
| recollect | `recollect`     | no                    |
| resize    | `retry_pricing` | no                    |
| review    | `manual_review` | yes                   |
| soft      | `pass` (noted)  | yes                   |

Dominance when several rules fail: reject > recollect > retry_pricing > manual_review.

- **Pass 1, eligibility** runs on verified facts only. Referencing `offer.*` here is a
  load-time error, which removes the FOIR circularity (FOIR needs EMI, EMI needs pricing).
- **Pass 2, affordability** runs on a priced offer (FOIR, EMI-to-income, income multiple,
  product cap, tenure). A breach returns `retry_pricing`; the graph increments
  `loop_count` and stops at `max_pricing_loops`.
- **Fail closed.** A missing fact is *unknown* (three-valued logic), never a pass. It
  yields `DATA_MISSING` at the rule's `on_missing_severity` (default `recollect`).
- **Reproducible.** `rules_version` = semver + hash of the canonical ruleset. Results
  are pure functions of ruleset and input, in ruleset order.
- Field names, parameter refs and stage rules are validated when the YAML loads.

Manual review: `ManualReviewCase` refuses approval when non-overridable failures
(consent, KYC, liveness, hard eligibility, fraud) are present, and requires a written
`override_reason` for every approval.

## Onboarding API (Slice 2)

| Method | Path | Purpose |
|---|---|---|
| POST | `/applications` | Start a demo application (`Idempotency-Key` header optional) |
| GET | `/applications/{id}` | Read it, with missing fields and `can_submit` |
| PATCH | `/applications/{id}` | Save or correct fields |
| POST | `/applications/{id}/submit` | Submit for review; no decision is made |

Details, screens and data flow: [docs/slice2-onboarding.md](docs/slice2-onboarding.md).

## Video check API (Slice 3)

| Method | Path | Purpose |
|---|---|---|
| GET | `/applications/{id}/consent/script?language=` | The exact consent wording (en, hi, kn, hi-en) |
| POST | `/applications/{id}/consent` | Classify a spoken or typed answer: yes, no or unclear |
| POST | `/applications/{id}/video-session` | LiveKit room token (503 when LiveKit is not configured) |
| POST | `/applications/{id}/liveness/challenge` | Guided steps for the simulated liveness check |
| POST | `/applications/{id}/liveness/result` | Submit the steps; single-use, expiring challenge |

Submitting also requires consent granted, the liveness check passed and synthetic identity details.
What is real, what is simulated, and how to set up LiveKit:
[docs/slice3-voice-video.md](docs/slice3-voice-video.md).

## Verification and reviewer API (Slice 4)

| Method | Path | Purpose |
|---|---|---|
| PUT | `/applications/{id}/identity` | Synthetic PAN, Aadhaar, date of birth, state (masked copies kept) |
| GET | `/admin/cases?status=` | Review queue (needs `X-Admin-Token`) |
| GET | `/admin/cases/{case_id}` | Claims against verified facts, rules, checks, timeline, versions |
| POST | `/admin/cases/{case_id}/decision` | The human decision; single use; approvals need a reason |

Submit now runs the simulated checks and the eligibility rules, then opens a review case.
A person decides every case. Admin is off unless `LW_ADMIN_TOKEN` is set.
Details, test scenarios and what is simulated:
[docs/slice4-verification-admin.md](docs/slice4-verification-admin.md).

## Next

Pricing engine, risk model training, LangGraph graph with Postgres checkpointer,
evaluation harness.
