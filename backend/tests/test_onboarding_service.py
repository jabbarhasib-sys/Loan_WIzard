from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import count

import pytest

from loan_wizard.onboarding import (
    ApplicationLockedError,
    ApplicationNotFoundError,
    InMemoryApplicationRepository,
    OnboardingService,
    SubmissionInvalidError,
)
from loan_wizard.schemas import ApplicationStatus, EmploymentType, FieldSource
from loan_wizard.schemas.onboarding import ApplicationFieldsUpdate, SubmitRequest
from loan_wizard.verification import RuleBasedConsentClassifier, SimulatedLivenessChecker
from loan_wizard.verification.service import VerificationService
from tests.flows import CONSENT_TRANSCRIPT, make_onboarding, verify_with_service

COMPLETE = {
    "full_name": "Asha Rao",
    "employment_type": EmploymentType.SALARIED,
    "monthly_income": Decimal("80000"),
    "requested_amount": Decimal("400000"),
    "requested_tenure_months": 36,
    "loan_purpose": "Home renovation",
}


@pytest.fixture
def repository() -> InMemoryApplicationRepository:
    return InMemoryApplicationRepository()


@pytest.fixture
def service(repository) -> OnboardingService:
    ticks = count()
    start = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)
    ids = count(1)
    return make_onboarding(
        repository,
        clock=lambda: start + timedelta(seconds=next(ticks)),
        id_factory=lambda: f"app_{next(ids):032d}",
    )


@pytest.fixture
def verification(repository) -> VerificationService:
    start = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)
    ticks = count()
    return VerificationService(
        repository,
        classifier=RuleBasedConsentClassifier(),
        liveness_checker=SimulatedLivenessChecker(),
        clock=lambda: start + timedelta(seconds=next(ticks)),
    )


def fill(service: OnboardingService, application_id: str, **overrides) -> None:
    service.update(application_id, ApplicationFieldsUpdate(**(COMPLETE | overrides)))


def ack(value: bool = True) -> SubmitRequest:
    return SubmitRequest(demo_acknowledged=value)


class TestStart:
    def test_new_draft_is_empty_and_not_submittable(self, service):
        view, created = service.start(None)
        assert created
        assert view.status is ApplicationStatus.IN_PROGRESS
        assert not view.can_submit
        assert len(view.missing_required_fields) == 6
        assert view.provenance == "applicant_claim"

    def test_same_idempotency_key_returns_same_application(self, service):
        first, created_first = service.start("key-1")
        second, created_second = service.start("key-1")
        assert created_first and not created_second
        assert first.application_id == second.application_id

    def test_different_keys_make_different_applications(self, service):
        assert service.start("a")[0].application_id != service.start("b")[0].application_id

    def test_concurrent_starts_with_one_key_create_one_application(self, repository):
        service = make_onboarding(repository)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: service.start("same-key"), range(32)))
        assert {view.application_id for view, _ in results} == {results[0][0].application_id}
        assert sum(created for _, created in results) == 1


class TestUpdate:
    def test_partial_updates_accumulate(self, service):
        app_id = service.start(None)[0].application_id
        service.update(app_id, ApplicationFieldsUpdate(full_name="Asha Rao"))
        view = service.update(app_id, ApplicationFieldsUpdate(requested_tenure_months=24))
        assert view.fields.full_name == "Asha Rao"
        assert view.fields.requested_tenure_months == 24
        assert "full_name" not in view.missing_required_fields

    def test_explicit_null_clears_a_field(self, service):
        app_id = service.start(None)[0].application_id
        service.update(app_id, ApplicationFieldsUpdate(full_name="Asha Rao"))
        view = service.update(app_id, ApplicationFieldsUpdate(full_name=None))
        assert view.fields.full_name is None
        assert "full_name" in view.missing_required_fields

    def test_correction_overwrites(self, service):
        app_id = service.start(None)[0].application_id
        fill(service, app_id)
        view = service.update(app_id, ApplicationFieldsUpdate(requested_amount="250000"))
        assert view.fields.requested_amount == Decimal("250000")

    def test_details_alone_do_not_make_an_application_submittable(self, service):
        app_id = service.start(None)[0].application_id
        fill(service, app_id)
        view = service.get(app_id)
        assert not view.can_submit
        assert view.verification.missing_steps == ["consent", "liveness", "identity"]

    def test_complete_draft_with_verification_can_submit(self, service, verification):
        app_id = service.start(None)[0].application_id
        fill(service, app_id)
        verify_with_service(verification, app_id)
        view = service.get(app_id)
        assert view.can_submit
        assert view.verification.missing_steps == []

    def test_unknown_application(self, service):
        with pytest.raises(ApplicationNotFoundError):
            service.update("app_missing", ApplicationFieldsUpdate(full_name="Asha Rao"))

    def test_typed_values_are_recorded_as_user_input_claims(self, service, repository):
        app_id = service.start(None)[0].application_id
        fill(service, app_id)
        extracted = repository.get(app_id).extracted
        assert extracted.full_name.source is FieldSource.USER_INPUT
        assert extracted.full_name.confidence == 1.0


class TestSubmit:
    def test_incomplete_application_lists_every_missing_field(self, service):
        app_id = service.start(None)[0].application_id
        service.update(app_id, ApplicationFieldsUpdate(full_name="Asha Rao"))
        with pytest.raises(SubmissionInvalidError) as caught:
            service.submit(app_id, ack())
        fields = {e.field for e in caught.value.field_errors}
        assert fields == {
            "employment_type",
            "monthly_income",
            "requested_amount",
            "requested_tenure_months",
            "loan_purpose",
            "consent",
            "liveness",
            "identity",
        }
        codes = {e.field: e.code for e in caught.value.field_errors}
        assert codes["monthly_income"] == "required"
        assert codes["consent"] == codes["liveness"] == codes["identity"] == "step_incomplete"

    def test_acknowledgement_is_required(self, service, verification):
        app_id = service.start(None)[0].application_id
        fill(service, app_id)
        verify_with_service(verification, app_id)
        with pytest.raises(SubmissionInvalidError) as caught:
            service.submit(app_id, ack(False))
        assert [e.field for e in caught.value.field_errors] == ["demo_acknowledged"]

    def test_failed_submit_leaves_the_draft_editable(self, service):
        app_id = service.start(None)[0].application_id
        with pytest.raises(SubmissionInvalidError):
            service.submit(app_id, ack())
        assert service.get(app_id).status is ApplicationStatus.IN_PROGRESS

    def test_successful_submit_makes_no_decision(self, service, verification):
        app_id = service.start(None)[0].application_id
        fill(service, app_id)
        verify_with_service(verification, app_id)
        response = service.submit(app_id, ack())
        assert response.status is ApplicationStatus.MANUAL_REVIEW
        assert response.decision_made is False
        assert "No decision" in response.message
        assert service.get(app_id).status is ApplicationStatus.MANUAL_REVIEW

    def test_submitted_application_is_locked(self, service, verification):
        app_id = service.start(None)[0].application_id
        fill(service, app_id)
        verify_with_service(verification, app_id)
        service.submit(app_id, ack())
        with pytest.raises(ApplicationLockedError):
            service.update(app_id, ApplicationFieldsUpdate(full_name="Someone Else"))
        with pytest.raises(ApplicationLockedError):
            service.submit(app_id, ack())
        assert not service.get(app_id).can_submit


class TestPrivacy:
    def test_timeline_records_events_never_values(self, service, repository, verification):
        app_id = service.start(None)[0].application_id
        fill(service, app_id)
        verify_with_service(verification, app_id)
        service.submit(app_id, ack())
        timeline = json.dumps([e.model_dump(mode="json") for e in repository.get(app_id).timeline])
        for secret in ("Asha", "80000", "Home renovation", CONSENT_TRANSCRIPT):
            assert secret not in timeline
        events = [e.event for e in repository.get(app_id).timeline]
        assert events == [
            "application_started",
            "fields_updated",
            "identity_submitted",
            "consent_granted",
            "liveness_challenge_issued",
            "liveness_passed",
            "application_submitted",
            "verification_completed",
            "eligibility_evaluated",
            "review_case_opened",
        ]

    def test_repository_returns_copies(self, service, repository):
        app_id = service.start(None)[0].application_id
        stored = repository.get(app_id)
        stored.status = ApplicationStatus.REJECTED
        assert repository.get(app_id).status is ApplicationStatus.IN_PROGRESS

    def test_failed_mutation_stores_nothing(self, repository, service):
        app_id = service.start(None)[0].application_id

        def explode(state):
            state.status = ApplicationStatus.REJECTED
            raise RuntimeError("boom")

        with pytest.raises(RuntimeError):
            repository.mutate(app_id, explode)
        assert repository.get(app_id).status is ApplicationStatus.IN_PROGRESS
