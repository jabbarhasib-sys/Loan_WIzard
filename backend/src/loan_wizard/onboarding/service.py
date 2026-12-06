from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from loan_wizard.onboarding.errors import SubmissionInvalidError
from loan_wizard.onboarding.guards import EDITABLE_STATUSES, require_editable
from loan_wizard.onboarding.pipeline import SubmissionPipeline, recollect_problems
from loan_wizard.onboarding.repository import ApplicationRepository
from loan_wizard.schemas import (
    ConsentStatus,
    ExtractedApplication,
    ExtractedField,
    FieldSource,
    GraphState,
    LivenessStatus,
)
from loan_wizard.schemas.identity import summary_from_claim
from loan_wizard.schemas.onboarding import (
    ApplicationFields,
    ApplicationFieldsUpdate,
    ApplicationView,
    FieldError,
    SubmitRequest,
    SubmitResponse,
)
from loan_wizard.schemas.verification import VerificationStep, VerificationSummary

COMPONENT = "onboarding"

FIELD_LABELS: dict[str, str] = {
    "full_name": "Full name",
    "employment_type": "Employment type",
    "monthly_income": "Monthly income",
    "requested_amount": "Loan amount",
    "requested_tenure_months": "Repayment period",
    "loan_purpose": "Loan purpose",
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _new_application_id() -> str:
    return f"app_{uuid4().hex}"


class OnboardingService:
    """Use cases for the borrower form. Pure application logic; no HTTP, no I/O."""

    def __init__(
        self,
        repository: ApplicationRepository,
        pipeline: SubmissionPipeline,
        clock: Callable[[], datetime] = _utc_now,
        id_factory: Callable[[], str] = _new_application_id,
    ) -> None:
        self._repository = repository
        self._pipeline = pipeline
        self._clock = clock
        self._id_factory = id_factory

    def start(self, idempotency_key: str | None) -> tuple[ApplicationView, bool]:
        key = idempotency_key or uuid4().hex

        def build() -> GraphState:
            state = GraphState(application_id=self._id_factory(), idempotency_key=key)
            return self._record(state, "application_started")

        state, created = self._repository.create_if_absent(key, build)
        return self._view(state), created

    def get(self, application_id: str) -> ApplicationView:
        return self._view(self._repository.get(application_id))

    def update(self, application_id: str, update: ApplicationFieldsUpdate) -> ApplicationView:
        def change(state: GraphState) -> GraphState:
            require_editable(state)
            extracted = state.extracted.model_copy(
                update={
                    name: self._claim(getattr(update, name)) for name in update.model_fields_set
                }
            )
            return self._record(state.model_copy(update={"extracted": extracted}), "fields_updated")

        return self._view(self._repository.mutate(application_id, change))

    def submit(self, application_id: str, request: SubmitRequest) -> SubmitResponse:
        def change(state: GraphState) -> GraphState:
            require_editable(state)
            problems = self._submission_problems(state, request)
            if problems:
                raise SubmissionInvalidError(problems)
            return self._pipeline.run(self._record(state, "application_submitted"))

        state = self._repository.mutate(application_id, change)
        if state.status in EDITABLE_STATUSES:
            # The checks could not be completed. The attempt is recorded; the applicant
            # is told which step to repeat.
            raise SubmissionInvalidError(recollect_problems(state.eligibility))
        return SubmitResponse(
            application_id=state.application_id,
            status=state.status,
            message="Application submitted for review. No decision has been made.",
            next_steps=[
                "A reviewer will check your details against the simulated verification results.",
                "Offers and pricing are not part of this demo yet.",
            ],
        )

    # -- helpers ---------------------------------------------------------------

    @staticmethod
    def _claim(value: Any) -> ExtractedField[Any]:
        """Wrap a typed value as an applicant claim. ``None`` clears the field."""
        if value is None:
            return ExtractedField()
        return ExtractedField(value=value, confidence=1.0, source=FieldSource.USER_INPUT)

    @staticmethod
    def _submission_problems(state: GraphState, request: SubmitRequest) -> list[FieldError]:
        problems = [
            FieldError(
                field=name,
                code="required",
                message=f"{FIELD_LABELS[name]} is required.",
            )
            for name in state.extracted.fields_needing_reask()
        ]
        problems.extend(OnboardingService._verification_problems(state))
        if not request.demo_acknowledged:
            problems.append(
                FieldError(
                    field="demo_acknowledged",
                    code="acknowledgement_required",
                    message="Confirm that you used fictional demo details.",
                )
            )
        return problems

    @staticmethod
    def _missing_steps(state: GraphState) -> list[VerificationStep]:
        missing: list[VerificationStep] = []
        if state.consent is None or state.consent.status is not ConsentStatus.GRANTED:
            missing.append("consent")
        if state.liveness is None or state.liveness.status is not LivenessStatus.PASSED:
            missing.append("liveness")
        if state.identity is None:
            missing.append("identity")
        return missing

    @staticmethod
    def _verification_problems(state: GraphState) -> list[FieldError]:
        problems: list[FieldError] = []
        for step in OnboardingService._missing_steps(state):
            if step == "consent" and state.consent and state.consent.status is ConsentStatus.DENIED:
                problems.append(
                    FieldError(
                        field="consent",
                        code="consent_declined",
                        message="Consent was declined, so this application cannot be submitted.",
                    )
                )
            else:
                problems.append(
                    FieldError(
                        field=step,
                        code="step_incomplete",
                        message=f"Complete the {step} step before submitting.",
                    )
                )
        return problems

    def _record(self, state: GraphState, event: str) -> GraphState:
        # Timeline entries carry event names only, never field values.
        return state.with_event(at=self._clock(), component=COMPONENT, event=event)

    @staticmethod
    def _view(state: GraphState) -> ApplicationView:
        extracted: ExtractedApplication = state.extracted
        missing = list(extracted.fields_needing_reask())
        missing_steps = OnboardingService._missing_steps(state)
        return ApplicationView(
            application_id=state.application_id,
            status=state.status,
            fields=ApplicationFields(
                full_name=extracted.full_name.value,
                employment_type=extracted.employment_type.value,
                monthly_income=extracted.monthly_income.value,
                requested_amount=extracted.requested_amount.value,
                requested_tenure_months=extracted.requested_tenure_months.value,
                loan_purpose=extracted.loan_purpose.value,
            ),
            missing_required_fields=missing,
            verification=VerificationSummary(
                consent_status=state.consent.status if state.consent else None,
                liveness_status=state.liveness.status if state.liveness else None,
                missing_steps=missing_steps,
            ),
            identity=summary_from_claim(state.identity) if state.identity else None,
            can_submit=(state.status in EDITABLE_STATUSES and not missing and not missing_steps),
            created_at=state.timeline[0].at,
            updated_at=state.timeline[-1].at,
        )
