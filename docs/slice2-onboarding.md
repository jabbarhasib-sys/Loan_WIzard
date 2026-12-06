# Slice 2: borrower onboarding

> **Updated in Slice 4:** submitting now runs simulated verification and the eligibility rules and
> leaves the application in `manual_review` until a reviewer decides. See `slice4-verification-admin.md`.

A person opens the demo, starts an application, fills in six details, reviews them,
and submits. The system records the application and **makes no decision**.

Everything here is synthetic. The UI tells people to use fictional details, and the
API labels every response `provenance: "applicant_claim"` because nothing has been
verified.

## The flow

```
Home ──Start──▶ Form ──Save and review──▶ Review ──Submit──▶ Submitted
                 ▲                           │
                 └────────Edit details───────┘
```

| Step | Screen | API call |
|---|---|---|
| Start | `/` | `POST /applications` |
| Enter details | `/apply/{id}` | `GET`, then `PATCH /applications/{id}` |
| Review and correct | `/apply/{id}/review` | `GET /applications/{id}` |
| Submit | same page | `POST /applications/{id}/submit` |

## What the user can see

| State | What they see |
|---|---|
| Loading | "Loading your application…" |
| Application not found | Red message with a link to start again |
| Server unreachable | "Cannot reach the server. Check your connection and try again." |
| Field invalid | Red border and a specific message under the field, plus a summary |
| Review, details missing | Amber note listing what to add; Submit is disabled; missing rows say "Not provided" |
| Review, acknowledgement unticked | Message under the checkbox after clicking Submit |
| Submitted | Green message "Application submitted. No decision has been made." and next steps |
| Edit after submission | Blue note that the application is locked |

## Data flow

1. The browser calls `/api/...` on the Next.js server only. `next.config.mjs` proxies
   those calls to FastAPI, so the browser never talks to the API directly and no CORS
   setup is needed.
2. FastAPI validates the request with the Pydantic models in `schemas/onboarding.py`.
3. `OnboardingService` applies the use case and stores a `GraphState` through the
   repository. The typed values are saved as `ExtractedField(source=USER_INPUT,
   confidence=1.0)` inside `GraphState.extracted`. This is the same object the later
   LangGraph workflow reads, so a voice flow can fill the same fields.
4. The response is an `ApplicationView` (or the `ApiError` envelope on failure).

## Contracts

Python models are the source of truth. `make types` exports JSON Schemas to
`shared/schemas/` and generates TypeScript types into `frontend/lib/generated/`.
A test (`test_contracts.py`) fails if the committed schemas drift from the models.

| Model | Used for |
|---|---|
| `ApplicationFieldsUpdate` | `PATCH` body. Omitted field = untouched; `null` = clear it |
| `ApplicationView` | Every read: values, `missing_required_fields`, `can_submit`, status |
| `SubmitRequest` | `{demo_acknowledged: bool}` |
| `SubmitResponse` | Message and next steps; `decision_made` can only be `false` |
| `ApiError` | `{code, message, field_errors: [{field, code, message}]}` for every failure |

Money travels as a string (`"80000.50"`) so it stays exact.

Status codes: `201` created, `200` replayed or updated, `404` unknown id, `409`
locked after submit, `422` validation or incomplete submission.

## File by file

**Backend** (`backend/src/loan_wizard/`)

| File | What it does |
|---|---|
| `schemas/onboarding.py` | Request and response models and the input rules (name, money, tenure, purpose) |
| `schemas/enums.py` | Adds the `SUBMITTED` application status |
| `onboarding/service.py` | The use cases: start, get, update, submit. No HTTP, no storage details |
| `onboarding/repository.py` | Storage interface plus a thread-safe in-memory version (lost on restart) |
| `onboarding/errors.py` | Domain errors with stable codes |
| `api/applications.py` | The four endpoints |
| `api/errors.py` | Converts every failure to the `ApiError` envelope with plain-language messages |
| `api/deps.py`, `api/main.py` | Wiring: builds the service at startup |
| `contracts.py` | The list of models shared with the frontend; used by the export script and the drift test |

**Frontend** (`frontend/`)

| File | What it does |
|---|---|
| `next.config.mjs` | Proxies `/api/*` to the backend (`BACKEND_URL`) |
| `lib/api.ts` | The only place that calls the backend; turns every failure into one error type |
| `lib/generated/*.ts` | Types generated from the backend schemas. Do not edit |
| `lib/labels.ts`, `lib/format.ts` | Display text and rupee/month formatting |
| `components/StartButton.tsx` | Creates the draft; one idempotency key per page view prevents duplicates |
| `components/ApplicationForm.tsx` | The six fields; shows the server's messages next to each field |
| `components/ReviewPanel.tsx` | The statement-style review, the acknowledgement and the submit result |
| `app/**` | Routes that mount the components |

## Rules worth knowing

- **No decisions.** Submitting moves the status to `submitted`. There is no approve,
  offer or decision endpoint (a test checks the OpenAPI paths).
- **Claims are not facts.** Form values never reach the rules engine. Only the
  verification toolset produces `VerifiedFacts`, and that arrives in a later slice.
- **Input limits are sanity checks.** Lending limits (minimum income, FOIR, amount
  caps) stay in `rules_v1.yaml` and are applied later.
- **No personal data in logs or timelines.** Timeline events store event names only,
  and validation messages never echo the submitted value.
- **Names allow any script**, including Hindi and Kannada.

## Run it

```bash
# backend
make install && make test

# frontend
cd frontend && npm install && npm run typecheck && npm run build

# both, with Docker
cp .env.example .env
docker compose up --build        # app on http://localhost:3000, API docs on :8000/docs

# without Docker: two terminals
cd backend  && uvicorn loan_wizard.api.main:app --reload
cd frontend && npm run dev
```

After changing a model in `schemas/onboarding.py`: `make types`, then commit
`shared/schemas` and `frontend/lib/generated`.

## Checks to perform by hand

1. Start, fill the form with a name like `A1` and a tenure of `500`; confirm both errors
   appear under the right fields.
2. Save valid details; on the review page, confirm values are formatted (₹, months).
3. Click Edit details, change the amount, return to review; confirm the new value.
4. Submit with the box unticked; confirm the message under the checkbox.
5. Tick it and submit; confirm the green message, then reload the page and confirm it
   still shows as submitted and the form is locked.
6. Stop the backend and click Save; confirm the "Cannot reach the server" message.

## Not in this slice

Real storage (Postgres), authentication, verification, the decision workflow, voice
and video, and automated frontend tests. The repository interface is the seam for
Postgres.
