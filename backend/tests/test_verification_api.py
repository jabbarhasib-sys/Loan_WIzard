from __future__ import annotations

import jwt
import pytest
from fastapi.testclient import TestClient

from loan_wizard.api.main import app
from tests.flows import complete_verification

SECRET = "api-test-secret-api-test-secret-123456"
VALID = {
    "full_name": "Asha Rao",
    "employment_type": "salaried",
    "monthly_income": "80000",
    "requested_amount": "400000",
    "requested_tenure_months": 36,
    "loan_purpose": "Home renovation",
}

LIVEKIT_ENV = {
    "LW_LIVEKIT_URL": "wss://demo.example.livekit.cloud",
    "LW_LIVEKIT_API_KEY": "devkey",
    "LW_LIVEKIT_API_SECRET": SECRET,
}


@pytest.fixture
def client(monkeypatch):
    for name in LIVEKIT_ENV:
        monkeypatch.delenv(name, raising=False)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def video_client(monkeypatch):
    for name, value in LIVEKIT_ENV.items():
        monkeypatch.setenv(name, value)
    with TestClient(app) as test_client:
        yield test_client


def start(client) -> str:
    return client.post("/applications").json()["application_id"]


def consent(client, app_id, **body):
    payload = {"language": "en", "transcript": "yes", "input_mode": "text"} | body
    return client.post(f"/applications/{app_id}/consent", json=payload)


@pytest.mark.parametrize("language", ["en", "hi", "kn", "hi-en"])
def test_consent_script_in_each_language(client, language):
    app_id = start(client)
    response = client.get(f"/applications/{app_id}/consent/script", params={"language": language})
    body = response.json()
    assert response.status_code == 200
    assert body["language"] == language
    assert body["prompt_text"]
    assert body["script_version"].startswith("consent-1.0.0+")


def test_consent_script_defaults_to_english_and_rejects_unknown_language(client):
    app_id = start(client)
    assert client.get(f"/applications/{app_id}/consent/script").json()["language"] == "en"
    bad = client.get(f"/applications/{app_id}/consent/script", params={"language": "fr"})
    assert bad.status_code == 422
    assert bad.json()["field_errors"][0]["field"] == "language"


def test_consent_granted_updates_the_application_view(client):
    app_id = start(client)
    outcome = consent(client, app_id, transcript="Yes, I agree").json()
    assert outcome["status"] == "granted"
    view = client.get(f"/applications/{app_id}").json()
    assert view["verification"]["consent_status"] == "granted"
    assert view["verification"]["missing_steps"] == ["liveness", "identity"]


def test_unclear_consent_asks_again_then_escalates(client):
    app_id = start(client)
    first = consent(client, app_id, transcript="maybe").json()
    assert (first["status"], first["attempts_remaining"]) == ("unclear", 1)
    second = consent(client, app_id, transcript="hmm").json()
    assert second["needs_manual_review"] is True
    third = consent(client, app_id, transcript="yes")
    assert third.status_code == 409
    assert third.json()["code"] == "consent_needs_review"


def test_declined_consent_blocks_submission_with_a_clear_message(client):
    app_id = start(client)
    client.patch(f"/applications/{app_id}", json=VALID)
    assert consent(client, app_id, transcript="no").json()["status"] == "denied"
    response = client.post(f"/applications/{app_id}/submit", json={"demo_acknowledged": True})
    errors = {e["field"]: e for e in response.json()["field_errors"]}
    assert errors["consent"]["code"] == "consent_declined"


def test_voice_answer_needs_a_confidence(client):
    app_id = start(client)
    response = consent(client, app_id, input_mode="voice")
    assert response.status_code == 422
    assert "confidence" in response.json()["field_errors"][0]["message"]


def test_voice_answer_with_poor_recognition_is_not_trusted(client):
    app_id = start(client)
    outcome = consent(client, app_id, input_mode="voice", asr_confidence=0.2).json()
    assert outcome["status"] == "unclear"
    assert "could not hear" in outcome["message"]


@pytest.mark.parametrize(
    "body",
    [
        {"language": "en", "transcript": "", "input_mode": "text"},
        {"language": "en", "transcript": "x" * 201, "input_mode": "text"},
        {"language": "xx", "transcript": "yes", "input_mode": "text"},
        {"language": "en", "transcript": "yes", "input_mode": "telepathy"},
        {"language": "en", "transcript": "yes", "input_mode": "text", "granted": True},
    ],
)
def test_malformed_consent_bodies_are_rejected(client, body):
    app_id = start(client)
    response = client.post(f"/applications/{app_id}/consent", json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_a_client_cannot_assert_consent_status_directly(client):
    app_id = start(client)
    response = client.post(
        f"/applications/{app_id}/consent",
        json={"language": "en", "transcript": "maybe", "input_mode": "text", "status": "granted"},
    )
    assert response.status_code == 422
    assert client.get(f"/applications/{app_id}").json()["verification"]["consent_status"] is None


def test_video_session_reports_when_video_is_not_configured(client):
    app_id = start(client)
    response = client.post(f"/applications/{app_id}/video-session")
    assert response.status_code == 503
    assert response.json()["code"] == "video_not_configured"
    assert "typing" in response.json()["message"]


def test_video_session_issues_a_scoped_token_when_configured(video_client):
    app_id = start(video_client)
    response = video_client.post(f"/applications/{app_id}/video-session")
    assert response.status_code == 201
    body = response.json()
    claims = jwt.decode(
        body["participant_token"], SECRET, algorithms=["HS256"], options={"verify_aud": False}
    )
    assert claims["video"]["room"] == body["room_name"] == f"lw-{app_id}"
    assert claims["video"]["canPublishData"] is False
    assert SECRET not in response.text


def test_video_session_for_unknown_application(video_client):
    response = video_client.post("/applications/app_nope/video-session")
    assert response.status_code == 404


def test_liveness_flow_over_http(client):
    app_id = start(client)
    challenge = client.post(f"/applications/{app_id}/liveness/challenge")
    assert challenge.status_code == 201
    steps = challenge.json()["steps"]
    assert len(steps) == 3

    wrong = client.post(
        f"/applications/{app_id}/liveness/result",
        json={"challenge_id": challenge.json()["challenge_id"], "completed_steps": steps[::-1]},
    )
    assert wrong.json()["status"] == "failed"
    assert wrong.json()["attempts_remaining"] == 2

    fresh = client.post(f"/applications/{app_id}/liveness/challenge").json()
    right = client.post(
        f"/applications/{app_id}/liveness/result",
        json={"challenge_id": fresh["challenge_id"], "completed_steps": fresh["steps"]},
    )
    assert right.json()["status"] == "passed"
    assert right.json()["provider"] == "simulated"
    again = client.post(f"/applications/{app_id}/liveness/challenge")
    assert again.status_code == 409
    assert again.json()["code"] == "liveness_already_passed"


def test_liveness_rejects_unknown_steps_and_stale_challenges(client):
    app_id = start(client)
    bad = client.post(
        f"/applications/{app_id}/liveness/result",
        json={"challenge_id": "c1", "completed_steps": ["fly"]},
    )
    assert bad.status_code == 422
    stale = client.post(
        f"/applications/{app_id}/liveness/result",
        json={"challenge_id": "c1", "completed_steps": []},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "liveness_challenge_invalid"


def test_verification_endpoints_404_for_unknown_applications(client):
    for method, path, body in [
        ("get", "/applications/app_nope/consent/script", None),
        (
            "post",
            "/applications/app_nope/consent",
            {"language": "en", "transcript": "y", "input_mode": "text"},
        ),
        ("post", "/applications/app_nope/liveness/challenge", None),
    ]:
        response = getattr(client, method)(path, **({"json": body} if body else {}))
        assert response.status_code == 404, path


def test_full_journey_with_verification_then_submit(client):
    app_id = start(client)
    client.patch(f"/applications/{app_id}", json=VALID)
    assert client.get(f"/applications/{app_id}").json()["can_submit"] is False
    complete_verification(client, app_id)
    submitted = client.post(f"/applications/{app_id}/submit", json={"demo_acknowledged": True})
    assert submitted.status_code == 200
    assert submitted.json()["decision_made"] is False
    locked = consent(client, app_id)
    assert locked.status_code == 409
    assert locked.json()["code"] == "application_locked"


def test_verification_never_exposes_decision_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    # Applicant-facing routes never decide anything. The only decision route is the
    # reviewer's, under /admin, and it needs the admin token.
    public = [p for p in paths if not p.startswith("/admin")]
    assert not [p for p in public if "approv" in p or "decision" in p or "offer" in p]
