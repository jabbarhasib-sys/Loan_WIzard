"""Tests for authentication, authorization, and rate limiting."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException

from loan_wizard.auth import (
    ApplicantIdentity,
    ReviewerIdentity,
    create_applicant_token,
    create_reviewer_token,
    require_applicant_ownership,
    require_reviewer_role,
    validate_production_config,
    verify_applicant_token,
    verify_reviewer_token,
)
from loan_wizard.config import Settings


class TestJWTTokenCreation:
    def test_create_applicant_token(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_applicant_token("app_123", settings)

        assert isinstance(token, str)
        assert len(token) > 0

        # Decode and verify
        payload = jwt.decode(token, "test-secret", algorithms=["HS256"])
        assert payload["sub"] == "app_123"
        assert payload["type"] == "applicant"
        assert "exp" in payload
        assert "iat" in payload
        assert "scopes" in payload
        assert "read" in payload["scopes"]
        assert "write" in payload["scopes"]

    def test_create_reviewer_token(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_reviewer_token("reviewer1", "reviewer", settings)

        payload = jwt.decode(token, "test-admin-secret", algorithms=["HS256"])
        assert payload["sub"] == "reviewer1"
        assert payload["type"] == "admin"
        assert payload["role"] == "reviewer"
        assert payload["scopes"] == ["read"]

    def test_create_supervisor_token(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_reviewer_token("supervisor1", "supervisor", settings)

        payload = jwt.decode(token, "test-admin-secret", algorithms=["HS256"])
        assert payload["role"] == "supervisor"
        assert "write" in payload["scopes"]

    def test_create_admin_token(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_reviewer_token("admin1", "admin", settings)

        payload = jwt.decode(token, "test-admin-secret", algorithms=["HS256"])
        assert payload["role"] == "admin"
        assert "manage_users" in payload["scopes"]


class TestTokenVerification:
    def test_verify_applicant_token_valid(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_applicant_token("app_123", settings)
        identity = verify_applicant_token(token, settings)

        assert isinstance(identity, ApplicantIdentity)
        assert identity.application_id == "app_123"

    def test_verify_applicant_token_wrong_secret(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_applicant_token("app_123", settings)

        wrong_settings = Settings(jwt_secret="wrong-secret", admin_jwt_secret="test-admin-secret")

        with pytest.raises(HTTPException):
            verify_applicant_token(token, wrong_settings)

    def test_verify_reviewer_token_valid(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_reviewer_token("reviewer1", "reviewer", settings)
        identity = verify_reviewer_token(token, settings)

        assert isinstance(identity, ReviewerIdentity)
        assert identity.reviewer_id == "reviewer1"
        assert identity.role == "reviewer"

    def test_verify_reviewer_token_wrong_secret(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_reviewer_token("reviewer1", "reviewer", settings)

        wrong_settings = Settings(jwt_secret="test-secret", admin_jwt_secret="wrong-admin-secret")

        with pytest.raises(HTTPException):
            verify_reviewer_token(token, wrong_settings)


class TestApplicantOwnership:
    def test_require_ownership_succeeds(self):
        applicant = ApplicantIdentity(application_id="app_123", scopes=["read", "write"])
        result = require_applicant_ownership("app_123", applicant)
        assert result == applicant

    def test_require_ownership_fails(self):
        applicant = ApplicantIdentity(application_id="app_123", scopes=["read", "write"])

        with pytest.raises(HTTPException) as exc_info:
            require_applicant_ownership("app_456", applicant)
        assert exc_info.value.status_code == 403


class TestReviewerRoles:
    def test_require_reviewer_role_succeeds(self):
        reviewer = ReviewerIdentity(reviewer_id="reviewer1", role="reviewer", scopes=["read"])
        checker = require_reviewer_role(["reviewer", "supervisor"])
        result = checker(reviewer)
        assert result == reviewer

    def test_require_supervisor_role_succeeds_for_supervisor(self):
        supervisor = ReviewerIdentity(
            reviewer_id="sup1", role="supervisor", scopes=["read", "write"]
        )
        checker = require_reviewer_role(["supervisor", "admin"])
        result = checker(supervisor)
        assert result == supervisor

    def test_require_admin_role_fails_for_reviewer(self):
        reviewer = ReviewerIdentity(reviewer_id="reviewer1", role="reviewer", scopes=["read"])
        checker = require_reviewer_role(["admin"])

        with pytest.raises(HTTPException) as exc_info:
            checker(reviewer)
        assert exc_info.value.status_code == 403


class TestProductionConfigValidation:
    def test_validate_passes_in_local(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "local")
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        # Should not raise
        validate_production_config(settings)

    def test_validate_fails_missing_jwt_secret_in_prod(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        settings = Settings(jwt_secret=None, admin_jwt_secret="test-admin-secret")

        with pytest.raises(RuntimeError) as exc_info:
            validate_production_config(settings)
        assert "JWT_SECRET" in str(exc_info.value)

    def test_validate_fails_missing_admin_jwt_secret_in_prod(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret=None)

        with pytest.raises(RuntimeError) as exc_info:
            validate_production_config(settings)
        assert "ADMIN_JWT_SECRET" in str(exc_info.value)


class TestTokenExpiration:
    def test_applicant_token_expiration(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_applicant_token("app_123", settings)
        payload = jwt.decode(token, "test-secret", algorithms=["HS256"])

        # Should expire in ~7 days
        exp_time = datetime.fromtimestamp(payload["exp"], tz=UTC)
        now = datetime.now(UTC)
        assert exp_time > now + timedelta(days=6)
        assert exp_time < now + timedelta(days=8)

    def test_reviewer_token_expiration(self):
        settings = Settings(jwt_secret="test-secret", admin_jwt_secret="test-admin-secret")
        token = create_reviewer_token("reviewer1", "reviewer", settings)
        payload = jwt.decode(token, "test-admin-secret", algorithms=["HS256"])

        # Should expire in ~8 hours
        exp_time = datetime.fromtimestamp(payload["exp"], tz=UTC)
        now = datetime.now(UTC)
        assert exp_time > now + timedelta(hours=7)
        assert exp_time < now + timedelta(hours=9)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
