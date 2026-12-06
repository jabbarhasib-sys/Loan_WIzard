from __future__ import annotations

from fastapi.testclient import TestClient

from loan_wizard.api.main import app


def test_health_and_policy_endpoints():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        body = client.get("/policy").json()
        assert body["rules_version"].startswith("1.0.0+")
        assert "ELG-001" in body["rule_ids"]
