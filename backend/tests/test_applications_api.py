from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from loan_wizard.api.main import app
from tests.flows import complete_verification

VALID = {
    "full_name": "Asha Rao",
    "employment_type": "salaried",
    "monthly_income": "80000",
    "requested_amount": "400000",
    "requested_tenure_months": 36,
    "loan_purpose": "Home renovation",
}


@pytest.fixture
def client():
    with TestClient(app) as test_client:  # fresh in-memory repository per test
        yield test_client


def start(client) -> str:
    response = client.post("/applications")
    assert response.status_code == 201
    return response.json()["application_id"]


def test_happy_path_start_fill_review_submit(client):
    app_id = start(client)

    saved = client.patch(f"/applications/{app_id}", json=VALID)
    assert saved.status_code == 200
    assert saved.json()["fields"]["full_name"] == "Asha Rao"
    # Details alone are not enough: consent and the liveness check come first.
    assert saved.json()["can_submit"] is False
    assert saved.json()["verification"]["missing_steps"] == ["consent", "liveness", "identity"]

    complete_verification(client, app_id)

    reviewed = client.get(f"/applications/{app_id}").json()
    assert reviewed["missing_required_fields"] == []
    assert reviewed["verification"]["missing_steps"] == []
    assert reviewed["can_submit"] is True

    submitted = client.post(f"/applications/{app_id}/submit", json={"demo_acknowledged": True})
    assert submitted.status_code == 200
    body = submitted.json()
    assert body["status"] == "manual_review"
    assert body["decision_made"] is False
    assert set(body) == {"application_id", "status", "message", "next_steps", "decision_made"}


def test_every_view_is_labelled_synthetic_and_unverified(client):
    view = client.post("/applications").json()
    assert view["provenance"] == "applicant_claim"
    assert "Synthetic demo" in view["notice"]


def test_idempotency_key_replays_with_200(client):
    first = client.post("/applications", headers={"Idempotency-Key": "demo-123"})
    second = client.post("/applications", headers={"Idempotency-Key": "demo-123"})
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["application_id"] == second.json()["application_id"]


def test_malformed_idempotency_key_is_rejected(client):
    response = client.post("/applications", headers={"Idempotency-Key": "bad key!"})
    assert response.status_code == 422
    assert response.json()["field_errors"][0]["field"] == "Idempotency-Key"


def test_validation_errors_use_the_envelope_with_friendly_messages(client):
    app_id = start(client)
    response = client.patch(
        f"/applications/{app_id}",
        json={
            "full_name": "A1",
            "employment_type": "astronaut",
            "monthly_income": "lots",
            "requested_amount": "10.123",
            "requested_tenure_months": 500,
            "loan_purpose": "x",
        },
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    by_field = {e["field"]: e for e in body["field_errors"]}
    assert by_field["full_name"]["message"].startswith("Use letters")
    assert by_field["employment_type"]["code"] == "invalid_choice"
    assert by_field["monthly_income"]["message"] == "Enter a valid number."
    assert by_field["requested_amount"]["code"] == "too_precise"
    assert by_field["requested_tenure_months"]["message"] == "Must be at most 120."
    assert by_field["loan_purpose"]["code"] == "too_short"


def test_validation_errors_never_echo_submitted_values(client):
    app_id = start(client)
    response = client.patch(f"/applications/{app_id}", json={"full_name": "Secret99 Person"})
    assert "Secret99" not in response.text


def test_unknown_and_empty_updates_are_rejected(client):
    app_id = start(client)
    unknown = client.patch(f"/applications/{app_id}", json={"approved": True})
    assert unknown.json()["field_errors"][0]["code"] == "unknown_field"
    empty = client.patch(f"/applications/{app_id}", json={})
    assert empty.status_code == 422
    assert "at least one field" in empty.json()["field_errors"][0]["message"]


def test_invalid_json_body(client):
    app_id = start(client)
    response = client.patch(
        f"/applications/{app_id}",
        content="{not json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["field_errors"][0]["code"] == "invalid_json"


def test_submit_incomplete_returns_field_level_errors(client):
    app_id = start(client)
    client.patch(f"/applications/{app_id}", json={"full_name": "Asha Rao"})
    response = client.post(f"/applications/{app_id}/submit", json={"demo_acknowledged": True})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "submission_invalid"
    messages = {e["field"]: e["message"] for e in body["field_errors"]}
    assert messages["monthly_income"] == "Monthly income is required."
    assert "full_name" not in messages


def test_submit_without_acknowledgement(client):
    app_id = start(client)
    client.patch(f"/applications/{app_id}", json=VALID)
    complete_verification(client, app_id)
    response = client.post(f"/applications/{app_id}/submit", json={"demo_acknowledged": False})
    assert response.status_code == 422
    assert [e["field"] for e in response.json()["field_errors"]] == ["demo_acknowledged"]


def test_submit_body_is_required(client):
    app_id = start(client)
    response = client.post(f"/applications/{app_id}/submit", json={})
    assert response.status_code == 422
    assert response.json()["field_errors"][0]["field"] == "demo_acknowledged"


def test_submitted_application_returns_409_on_edit_and_resubmit(client):
    app_id = start(client)
    client.patch(f"/applications/{app_id}", json=VALID)
    complete_verification(client, app_id)
    client.post(f"/applications/{app_id}/submit", json={"demo_acknowledged": True})
    edit = client.patch(f"/applications/{app_id}", json={"full_name": "Someone Else"})
    again = client.post(f"/applications/{app_id}/submit", json={"demo_acknowledged": True})
    assert edit.status_code == again.status_code == 409
    assert edit.json()["code"] == "application_locked"
    assert client.get(f"/applications/{app_id}").json()["status"] == "manual_review"


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("get", "/applications/app_nope", {}),
        ("patch", "/applications/app_nope", {"json": {"full_name": "Asha Rao"}}),
        ("post", "/applications/app_nope/submit", {"json": {"demo_acknowledged": True}}),
    ],
)
def test_unknown_application_is_a_404_envelope(client, method, path, kwargs):
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 404
    assert response.json()["code"] == "application_not_found"


def test_openapi_exposes_no_approval_or_decision_endpoint(client):
    paths = client.get("/openapi.json").json()["paths"]
    # Applicant-facing routes never decide anything. The only decision route is the
    # reviewer's, under /admin, and it needs the admin token.
    public = [p for p in paths if not p.startswith("/admin")]
    assert not [p for p in public if "approv" in p or "decision" in p or "offer" in p]
