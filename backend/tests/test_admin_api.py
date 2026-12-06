from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from loan_wizard.api.main import app
from tests.flows import complete_verification
from tests.test_applications_api import VALID

TOKEN = "unit-test-admin-token-123456"
AUTH = {"X-Admin-Token": TOKEN}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LW_ADMIN_TOKEN", TOKEN)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def no_admin_client(monkeypatch):
    monkeypatch.delenv("LW_ADMIN_TOKEN", raising=False)
    with TestClient(app) as test_client:
        yield test_client


def submit(client, scenario: str = "C") -> str:
    """A submitted application for the given scenario; returns the case id."""
    app_id = client.post("/applications").json()["application_id"]
    client.patch(f"/applications/{app_id}", json=VALID)
    complete_verification(client, app_id, scenario)
    response = client.post(f"/applications/{app_id}/submit", json={"demo_acknowledged": True})
    assert response.status_code == 200, response.text
    return f"case_{app_id.removeprefix('app_')}"


def decide(client, case_id, **body):
    payload = {"reviewer_id": "officer.one", "decision": "approve"} | body
    return client.post(f"/admin/cases/{case_id}/decision", json=payload, headers=AUTH)


class TestAuth:
    def test_disabled_without_a_configured_token(self, no_admin_client):
        for path in ("/admin/cases", "/admin/cases/case_x"):
            response = no_admin_client.get(path, headers=AUTH)
            assert response.status_code == 404
            assert response.json()["code"] == "not_found"
        post = no_admin_client.post("/admin/cases/case_x/decision", headers=AUTH, json={})
        assert post.status_code == 404

    def test_missing_token(self, client):
        response = client.get("/admin/cases")
        assert response.status_code == 401
        assert response.json()["code"] == "admin_unauthorized"

    @pytest.mark.parametrize("token", ["wrong", "", TOKEN + "x", TOKEN[:-1]])
    def test_wrong_token(self, client, token):
        response = client.get("/admin/cases", headers={"X-Admin-Token": token})
        assert response.status_code == 401

    def test_correct_token(self, client):
        assert client.get("/admin/cases", headers=AUTH).status_code == 200

    def test_auth_applies_to_every_admin_route(self, client):
        case_id = submit(client)
        assert client.get(f"/admin/cases/{case_id}").status_code == 401
        assert client.post(f"/admin/cases/{case_id}/decision", json={}).status_code == 401

    def test_applicant_routes_need_no_token(self, client):
        assert client.post("/applications").status_code == 201

    def test_a_short_token_stops_the_service_from_starting(self, monkeypatch):
        monkeypatch.setenv("LW_ADMIN_TOKEN", "short")
        with pytest.raises(ValueError, match="at least 16"):  # noqa: SIM117
            with TestClient(app):
                pass

    def test_an_empty_token_disables_admin(self, monkeypatch):
        monkeypatch.setenv("LW_ADMIN_TOKEN", "")
        with TestClient(app) as test_client:
            assert test_client.get("/admin/cases", headers=AUTH).status_code == 404


class TestQueue:
    def test_pending_cases_are_listed_oldest_first(self, client):
        first, second = submit(client), submit(client, "G")
        cases = client.get("/admin/cases", headers=AUTH).json()["cases"]
        assert [c["case_id"] for c in cases] == [first, second]
        assert cases[0]["recommendation"] == "pass"
        assert cases[1]["recommendation"] == "manual_review"
        assert cases[1]["reason_codes"] == ["GEO_MISMATCH"]
        assert cases[0]["applicant_name"] == "Asha Rao"

    def test_status_filter(self, client):
        case_id = submit(client)
        decide(client, case_id, override_reason="Documents look fine to me")
        pending = client.get("/admin/cases", headers=AUTH).json()["cases"]
        approved = client.get(
            "/admin/cases", params={"status": "approved_for_offer"}, headers=AUTH
        ).json()["cases"]
        everything = client.get("/admin/cases", params={"status": "all"}, headers=AUTH).json()
        assert pending == []
        assert [c["case_id"] for c in approved] == [case_id]
        assert len(everything["cases"]) == 1

    def test_unknown_filter_is_rejected(self, client):
        response = client.get("/admin/cases", params={"status": "bogus"}, headers=AUTH)
        assert response.status_code == 422

    def test_in_progress_applications_are_not_cases(self, client):
        client.post("/applications")
        assert client.get("/admin/cases", headers=AUTH).json()["cases"] == []


class TestCaseDetail:
    def test_detail_shows_claims_against_verified_facts(self, client):
        detail = client.get(f"/admin/cases/{submit(client, 'N')}", headers=AUTH).json()
        rows = {r["field"]: r for r in detail["comparison"]}
        assert rows["full_name"] == {
            "field": "full_name",
            "label": "Name (claimed vs on PAN)",
            "claimed": "Asha Rao",
            "verified": "Rohan Verma",
            "match": "mismatch",
        }
        assert rows["monthly_income"]["match"] == "match"
        assert rows["region"]["match"] == "match"
        assert detail["recommendation"] == "manual_review"
        assert "Synthetic demo" in detail["notice"]

    def test_detail_lists_rules_providers_versions_and_hash(self, client):
        detail = client.get(f"/admin/cases/{submit(client, 'M')}", headers=AUTH).json()
        failed = [r for r in detail["rules"] if r["status"] != "passed"]
        assert [r["reason_code"] for r in failed] == ["INCOME_MISMATCH"]
        assert failed[0]["description"].startswith("Declared income")
        assert len(detail["providers"]) == 5
        assert {p["provider"] for p in detail["providers"]} == {"simulated"}
        assert detail["versions"]["rules_version"].startswith("1.0.0+")
        assert len(detail["input_snapshot_hash"]) == 64
        assert detail["review"]["status"] == "pending"
        events = [e["event"] for e in detail["timeline"]]
        assert events[0] == "application_started"
        assert events[-1] == "review_case_opened"

    def test_non_overridable_cases_cannot_be_approved(self, client):
        detail = client.get(f"/admin/cases/{submit(client, 'S')}", headers=AUTH).json()
        assert detail["can_approve"] is False
        assert detail["non_overridable_reason_codes"] == ["FRAUD_SPOOF_DETECTED"]

    def test_review_flag_cases_can_be_approved(self, client):
        detail = client.get(f"/admin/cases/{submit(client, 'G')}", headers=AUTH).json()
        assert detail["can_approve"] is True

    @pytest.mark.parametrize("case_id", ["case_unknown", "nonsense", "app_abc"])
    def test_unknown_case(self, client, case_id):
        response = client.get(f"/admin/cases/{case_id}", headers=AUTH)
        assert response.status_code == 404
        assert response.json()["code"] == "case_not_found"


class TestDecisions:
    def test_approval_with_a_reason_is_recorded_and_audited(self, client):
        case_id = submit(client, "G")
        response = decide(client, case_id, override_reason="Address confirmed by phone call")
        assert response.status_code == 200
        detail = response.json()
        assert detail["status"] == "approved_for_offer"
        assert detail["review"]["decision"] == "approve"
        assert detail["review"]["reviewer_id"] == "officer.one"
        audit = detail["audit_log"][-1]
        assert audit["reviewer_id"] == "officer.one"
        assert audit["override_reason"] == "Address confirmed by phone call"
        assert audit["final_status"] == "approved_for_offer"
        assert audit["eligibility_outcome"] == "manual_review"
        assert detail["timeline"][-1]["event"] == "review_approve"

    def test_applicant_sees_the_outcome_and_stays_locked(self, client):
        case_id = submit(client)
        decide(client, case_id, override_reason="Everything checks out fine")
        app_id = "app_" + case_id.removeprefix("case_")
        assert client.get(f"/applications/{app_id}").json()["status"] == "approved_for_offer"
        assert client.patch(f"/applications/{app_id}", json={"full_name": "X Y"}).status_code == 409

    def test_approval_requires_a_reason(self, client):
        response = decide(client, submit(client))
        assert response.status_code == 422
        error = response.json()["field_errors"][0]
        assert (error["field"], error["code"]) == ("override_reason", "required")

    def test_a_too_short_reason_is_rejected(self, client):
        response = decide(client, submit(client), override_reason="ok fine")
        assert response.status_code == 422
        assert response.json()["field_errors"][0]["code"] == "too_short"

    def test_failed_approval_leaves_the_case_pending(self, client):
        case_id = submit(client)
        decide(client, case_id)
        assert client.get("/admin/cases", headers=AUTH).json()["cases"][0]["case_id"] == case_id

    def test_non_overridable_approval_is_a_409(self, client):
        case_id = submit(client, "S")
        response = decide(client, case_id, override_reason="I trust this applicant fully")
        assert response.status_code == 409
        body = response.json()
        assert body["code"] == "non_overridable_failures"
        assert "FRAUD_SPOOF_DETECTED" in body["message"]
        assert client.get(f"/admin/cases/{case_id}", headers=AUTH).json()["status"] == (
            "manual_review"
        )

    @pytest.mark.parametrize("letter", ["S", "L", "B", "F"])
    def test_no_hard_failure_can_ever_be_approved(self, client, letter):
        response = decide(
            client, submit(client, letter), override_reason="Overriding for this applicant"
        )
        assert response.status_code == 409

    def test_a_recommended_rejection_can_be_rejected_by_a_person(self, client):
        case_id = submit(client, "L")
        response = decide(client, case_id, decision="reject")
        assert response.status_code == 200
        assert response.json()["status"] == "rejected"

    def test_recollect_reopens_the_application_for_the_applicant(self, client):
        case_id = submit(client, "N")
        detail = decide(client, case_id, decision="recollect").json()
        assert detail["status"] == "recollecting"
        app_id = "app_" + case_id.removeprefix("case_")
        assert (
            client.patch(
                f"/applications/{app_id}", json={"loan_purpose": "Medical expenses"}
            ).status_code
            == 200
        )
        corrected = client.put(
            f"/applications/{app_id}/identity",
            json={
                "pan": "TSTPC1234X",
                "aadhaar": "112233445566",
                "date_of_birth": "1995-04-12",
                "region": "KA",
            },
        )
        assert corrected.status_code == 200
        resubmitted = client.post(
            f"/applications/{app_id}/submit", json={"demo_acknowledged": True}
        )
        assert resubmitted.status_code == 200
        again = client.get(f"/admin/cases/{case_id}", headers=AUTH).json()
        assert again["status"] == "manual_review"
        assert again["review"]["status"] == "pending"
        assert len(again["audit_log"]) == 1  # the earlier decision stays on record

    def test_a_decision_is_single_use(self, client):
        case_id = submit(client)
        assert (
            decide(client, case_id, override_reason="Everything checks out fine").status_code == 200
        )
        second = decide(client, case_id, decision="reject")
        assert second.status_code == 409
        assert second.json()["code"] == "case_already_decided"
        assert client.get(f"/admin/cases/{case_id}", headers=AUTH).json()["status"] == (
            "approved_for_offer"
        )

    @pytest.mark.parametrize("reviewer", ["", "A", "Has Space", "UPPER", "x" * 41])
    def test_reviewer_id_must_be_well_formed(self, client, reviewer):
        response = decide(client, submit(client), reviewer_id=reviewer)
        assert response.status_code == 422

    def test_unknown_fields_and_decisions_are_rejected(self, client):
        case_id = submit(client)
        assert decide(client, case_id, decision="maybe").status_code == 422
        assert decide(client, case_id, status="approved").status_code == 422

    def test_decision_on_an_unknown_case(self, client):
        assert decide(client, "case_nope").status_code == 404

    def test_the_rules_never_decide_by_themselves(self, client):
        case_id = submit(client)  # a clean applicant: recommendation PASS
        status = client.get(f"/admin/cases/{case_id}", headers=AUTH).json()["status"]
        assert status == "manual_review"
