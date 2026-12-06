# Slice 3: voice and video check

> **Updated in Slice 4:** submit also requires synthetic identity details, and a submitted application
> waits in `manual_review`. See `slice4-verification-admin.md`.

Before submitting, the applicant now confirms **consent** (spoken or typed, in English,
Hindi, Kannada or Hinglish) and completes a guided **liveness check**, optionally with
their camera on in a LiveKit room.

## Real and simulated

| Part | Status |
|---|---|
| Consent wording, versioned and hashed | Real |
| Consent classifier (yes / no / unclear) | Real, rule-based baseline. Not a trained model |
| Low-confidence speech is never trusted | Real |
| Attempt limits and escalation to a person | Real |
| LiveKit access tokens and room join | Real (needs your keys) |
| Challenge generation: random, single-use, expiring | Real |
| **Liveness verdict** | **Simulated.** It checks that the guided steps were reported in order. It does not look at the video |
| Browser speech recognition | Real, but runs in the browser vendor's service. Chrome, Edge, Safari only |

Every liveness response carries `provider: "simulated"` and the UI says so.

## The flow

```
Review ──Video check──▶ 1. Camera (optional) ─▶ 2. Consent ─▶ 3. Liveness ──▶ Review ──▶ Submit
```

| Step | Screen | API call |
|---|---|---|
| Camera | `/apply/{id}/verify` | `POST .../video-session` |
| Consent | same | `GET .../consent/script`, `POST .../consent` |
| Liveness | same | `POST .../liveness/challenge`, then `.../liveness/result` |

## What the user can see

| State | What they see |
|---|---|
| Video not configured | Blue note: "Video checks are not set up on this server. You can still answer by typing." |
| Camera or mic blocked | Red note telling them to allow access or continue without video |
| Speech unsupported | Only the typing box is shown |
| Speech not heard or poorly recognised | "We could not hear that clearly. Try again, or type your answer." |
| Consent unclear | Asked again, with tries left (two in total) |
| Consent unclear twice | "A person will need to follow up." The step closes |
| Consent declined | "This application cannot continue." Submission stays blocked |
| Challenge expired (90 s) | Amber note and a "Start a new challenge" button |
| Steps did not match | Red message and tries left (three in total), then a person follows up |
| Both done | Green messages and a "Continue to review" button |

## Concepts

**LiveKit.** A media server. People join a *room* and publish audio/video *tracks*. To
join they need an *access token*: a short signed note saying "this identity may enter
this room". Only our backend can sign tokens, because only it holds the API secret. The
browser gets a token valid for 15 minutes, for one room, that can send audio and video
and nothing else. A later slice adds an AI participant to the same room (LiveKit
Agents); that is how an agent "joins the call".

**Why consent is a constrained classifier.** An LLM asked "did they consent?" can be
talked into yes. Here the output can only be `granted`, `denied` or `unclear`, the
answer must be short, and anything ambiguous ("maybe", "yes but only if…", "yes no") is
`unclear` and asked again. Consent is granted only for an unambiguous yes. The wording
shown, its version hash, the classifier version and the transcript are stored with the
result so the decision can be replayed.

**Why liveness is simulated.** Real liveness needs computer vision on the video (blink
detection, head pose, spoof and deepfake signals). That is a separate, larger build, and
a button that merely claims "passed" would be misleading, so the result is labelled
simulated. The `LivenessChecker` interface is the seam: a vision checker replaces
`SimulatedLivenessChecker` without changing the API or the UI.

**Speech to text.** This slice uses the browser's built-in recogniser so it works with
no key. Production should send the audio to a speech service you control (for example
Deepgram or Sarvam), with the applicant told where their voice goes.

## Data flow

1. The page calls `/api/...`; Next.js proxies to FastAPI.
2. `VerificationService` validates the request, classifies the answer, and updates the
   same `GraphState` Slice 2 uses (`consent`, `liveness_challenge`, `liveness`).
3. `ApplicationView.verification` reports `consent_status`, `liveness_status` and
   `missing_steps`. `can_submit` is true only when details and both steps are done.

## Endpoints

| Method | Path | Success | Notable errors |
|---|---|---|---|
| GET | `/applications/{id}/consent/script?language=` | 200 | 404, 422 unknown language |
| POST | `/applications/{id}/consent` | 200 | 409 `consent_already_recorded`, `consent_needs_review` |
| POST | `/applications/{id}/video-session` | 201 | 503 `video_not_configured` |
| POST | `/applications/{id}/liveness/challenge` | 201 | 409 `liveness_already_passed`, `liveness_needs_review` |
| POST | `/applications/{id}/liveness/result` | 200 | 409 `liveness_challenge_invalid`, `liveness_challenge_expired` |

All of them also return 404 for an unknown application and 409 `application_locked`
after submission.

## File by file

**Backend** (`backend/src/loan_wizard/`)

| File | What it does |
|---|---|
| `verification/consent_scripts.py` | The consent wording per language and its version hash |
| `verification/consent_classifier.py` | `ConsentClassifier` interface and the rule-based baseline |
| `verification/liveness.py` | Challenge generator, `LivenessChecker` interface, simulated checker |
| `verification/video.py` | LiveKit token issuer (least-privilege grants) and room naming |
| `verification/service.py` | The use cases and their rules (attempt limits, expiry, single use) |
| `schemas/verification.py` | Stored models and HTTP contracts |
| `schemas/base.py` | Base class that marks defaulted response fields as always present for TypeScript |
| `onboarding/guards.py` | Shared "submitted applications are read-only" check |
| `api/verification.py` | The five endpoints |
| `config.py` | Adds the three optional LiveKit settings |

**Frontend** (`frontend/`)

| File | What it does |
|---|---|
| `components/VerificationFlow.tsx` | The three numbered steps and the way back to review |
| `components/VideoPanel.tsx` | Joins the room, shows the camera preview, handles every failure |
| `components/ConsentStep.tsx` | Shows the wording, takes a spoken or typed answer |
| `components/LivenessStep.tsx` | Shows the steps with a countdown and submits them |
| `lib/speech.ts` | Thin wrapper over the browser's speech recogniser |
| `components/ReviewPanel.tsx` | Now shows a Checks section and blocks submit until both are done |

## Changes to earlier slices

- Submitting needs `consent` granted and `liveness` passed, in addition to the six details.
  A missing step is reported like a missing field (`field: "consent"`).
- `ApplicationView` gains `verification`.
- `ConsentResult` gains `language` and `input_mode`.
- `ApplicationStatus` is unchanged. Response fields with defaults are now always present
  in the generated TypeScript types.

## Set up LiveKit (optional, about 10 minutes)

1. Create a free project at LiveKit Cloud.
2. Open the project's Settings, then Keys. Copy the **WebSocket URL** (starts `wss://`)
   and create an API key. Copy the key and the secret.
3. In `.env` (copied from `.env.example`) set:
   ```
   LW_LIVEKIT_URL=wss://your-project.livekit.cloud
   LW_LIVEKIT_API_KEY=...
   LW_LIVEKIT_API_SECRET=...
   ```
4. Restart the backend. Check: `curl -X POST localhost:8000/applications/<id>/video-session`
   returns a token instead of `video_not_configured`.
5. Open the video check page on `http://localhost:3000` (browsers allow the camera on
   localhost). A deployed site needs HTTPS.

Never commit `.env`. If the secret leaks, rotate it in the LiveKit dashboard.

## Run it

```bash
make check                          # lint, 265 backend tests, frontend typecheck
cd frontend && npm install && npm run build
docker compose up --build           # http://localhost:3000
```

After changing a contract: `make types`, then commit `shared/schemas` and
`frontend/lib/generated`.

## Checks to perform by hand

1. Without LiveKit keys: Turn on camera shows the "not set up" note; consent by typing works.
2. Type `maybe`, then `hmm`: the second answer says a person must follow up, and further
   answers are refused.
3. New application: type `no`. Confirm the declined message and that Submit stays blocked.
4. New application: switch the language to Hindi and confirm the wording changes, then
   type `haan`. In Chrome, try Speak your answer and say "haan" instead.
5. Start the liveness check, wait 90 seconds, press "I did these steps": the expired
   message appears. Start a new one and confirm it.
6. With LiveKit keys: Turn on camera, allow access, see yourself. Open the LiveKit
   dashboard and confirm a room named `lw-app_...` has one participant.
7. Block the camera in browser settings and try again: the blocked-access message appears.
8. Finish both steps, fill the details, submit, then reload and confirm it stays locked.

## Safety notes

- The endpoints are unauthenticated, as in Slice 2. Anyone with an application id can
  act on it. Authentication arrives before any real data.
- The consent transcript is stored as evidence (200 characters at most). Timeline events
  hold names only. Video is not recorded or stored by this slice.
- Browser speech recognition may send audio to the browser vendor. The UI says so.
- Hindi, Kannada and Hinglish wording are demo translations. Have native speakers and
  your compliance lead review them before real use.

## Not in this slice

Recording consent video, real liveness analysis, an AI participant in the room, server
speech-to-text, identity document checks, and authentication.
