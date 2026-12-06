"""Full PAN and Aadhaar numbers must never be stored, returned or logged."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from loan_wizard.api.main import app
from tests.flows import SYNTHETIC_AADHAAR, identity_payload
from tests.test_applications_api import VALID

TOKEN = "privacy-test-admin-token-123456"
PAN = "TSTPC1234X"
FORBIDDEN = (PAN, SYNTHETIC_AADHAAR, "1122 3344 5566", "11223344")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LW_ADMIN_TOKEN", TOKEN)
    with TestClient(app) as test_client:
        yield test_client


def run_journey(client: TestClient) -> tuple[str, list[str]]:
    """Whole journey with a spaced Aadhaar; returns the application id and every response body."""
    bodies: list[str] = []

    def call(method: str, path: str, **kwargs):
        response = getattr(client, method)(path, **kwargs)
        bodies.append(response.text)
        return response

    app_id = call("post", "/applications").json()["application_id"]
    call("patch", f"/applications/{app_id}", json=VALID)
    call(
        "put",
        f"/applications/{app_id}/identity",
        json=identity_payload(aadhaar="1122 3344 5566"),
    )
    call(
        "post",
        f"/applications/{app_id}/consent",
        json={"language": "en", "transcript": "yes", "input_mode": "text"},
    )
    challenge = call("post", f"/applications/{app_id}/liveness/challenge").json()
    call(
        "post",
        f"/applications/{app_id}/liveness/result",
        json={"challenge_id": challenge["challenge_id"], "completed_steps": challenge["steps"]},
    )
    call("get", f"/applications/{app_id}")
    call("post", f"/applications/{app_id}/submit", json={"demo_acknowledged": True})
    case_id = f"case_{app_id.removeprefix('app_')}"
    headers = {"X-Admin-Token": TOKEN}
    call("get", "/admin/cases", params={"status": "all"}, headers=headers)
    call("get", f"/admin/cases/{case_id}", headers=headers)
    call(
        "post",
        f"/admin/cases/{case_id}/decision",
        headers=headers,
        json={
            "reviewer_id": "officer.one",
            "decision": "approve",
            "override_reason": "Looks fine.",
        },
    )
    call("get", f"/admin/cases/{case_id}", headers=headers)
    return app_id, bodies


def test_no_response_contains_a_full_number(client):
    _, bodies = run_journey(client)
    assert len(bodies) >= 10
    for body in bodies:
        for secret in FORBIDDEN:
            assert secret not in body


def test_masked_forms_are_what_comes_back(client):
    app_id, _ = run_journey(client)
    identity = client.get(f"/applications/{app_id}").json()["identity"]
    assert identity["pan_masked"] == "TST******X"
    assert identity["aadhaar_masked"] == "XXXX XXXX 5566"


def test_nothing_stored_holds_a_full_number(client):
    app_id, _ = run_journey(client)
    repository = app.state.onboarding._repository
    dump = repository.get(app_id).model_dump_json()
    for secret in FORBIDDEN:
        assert secret not in dump


def test_nothing_is_logged_or_printed(client, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    run_journey(client)
    output = capfd.readouterr()
    everything = caplog.text + output.out + output.err
    for secret in FORBIDDEN:
        assert secret not in everything


@pytest.mark.parametrize(
    "payload",
    [
        identity_payload(pan="ABCDE1234F"),
        identity_payload(aadhaar="234567890123"),
        identity_payload(pan="TSTPZ1234X"),
    ],
)
def test_rejected_numbers_are_not_echoed(client, payload):
    app_id = client.post("/applications").json()["application_id"]
    response = client.put(f"/applications/{app_id}/identity", json=payload)
    assert response.status_code == 422
    for value in (payload["pan"], payload["aadhaar"]):
        assert value not in response.text


def test_a_failed_identity_submission_stores_nothing(client):
    app_id = client.post("/applications").json()["application_id"]
    client.put(f"/applications/{app_id}/identity", json=identity_payload(pan="ABCDE1234F"))
    assert client.get(f"/applications/{app_id}").json()["identity"] is None
