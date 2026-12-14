"""Reviewer use cases: list the queue, open a case, record a human decision."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from loan_wizard.onboarding.errors import (
    ApplicationNotFoundError,
    CaseNotFoundError,
    ReviewInvalidError,
    StepConflictError,
)
from loan_wizard.onboarding.pipeline import application_id_for
from loan_wizard.onboarding.repository import ApplicationRepository
from loan_wizard.review.comparison import build_comparison
from loan_wizard.rules import RulesEngine
from loan_wizard.schemas import (
    ApplicationStatus,
    AuditRecord,
    GraphState,
    ManualReviewCase,
    ReviewDecision,
    ReviewStatus,
)
from loan_wizard.schemas.admin import (
    CaseDetail,
    CaseList,
    CaseSummary,
    DecisionRequest,
    QueueFilter,
    RuleOutcomeView,
)
from loan_wizard.schemas.onboarding import FieldError

COMPONENT = "review"
MIN_REASON_LENGTH = 10

_STATUS_AFTER = {
    ReviewDecision.APPROVE: ApplicationStatus.APPROVED_FOR_OFFER,
    ReviewDecision.REJECT: ApplicationStatus.REJECTED,
    ReviewDecision.RECOLLECT: ApplicationStatus.RECOLLECTING,
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ReviewService:
    def __init__(
        self,
        repository: ApplicationRepository,
        engine: RulesEngine,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._repository = repository
        self._engine = engine
        self._clock = clock

    def list_cases(self, queue: QueueFilter) -> CaseList:
        cases = [
            self._summary(state)
            for state in self._repository.list_all()
            if state.review is not None
            and (queue is QueueFilter.ALL or state.status.value == queue.value)
        ]
        return CaseList(cases=cases)

    def get_case(self, case_id: str) -> CaseDetail:
        return self._detail(self._load(case_id))

    def decide(self, case_id: str, request: DecisionRequest) -> CaseDetail:
        application_id = self._application_id(case_id)
        reason = request.override_reason or None

        def change(state: GraphState) -> GraphState:
            review = state.review
            if review is None:
                raise CaseNotFoundError
            if review.status is ReviewStatus.DECIDED or state.status is not (
                ApplicationStatus.MANUAL_REVIEW
            ):
                raise StepConflictError(
                    "case_already_decided", "This case has already been decided."
                )
            if request.decision is ReviewDecision.APPROVE and review.non_overridable_reason_codes:
                raise StepConflictError(
                    "non_overridable_failures",
                    "A reviewer cannot approve a case with these failures: "
                    + ", ".join(review.non_overridable_reason_codes)
                    + ". Reject it or ask the applicant to correct it.",
                )
            needs_reason = request.decision is ReviewDecision.APPROVE
            too_short = reason is not None and len(reason) < MIN_REASON_LENGTH
            if (needs_reason and reason is None) or too_short:
                raise ReviewInvalidError(
                    [
                        FieldError(
                            field="override_reason",
                            code="required" if reason is None else "too_short",
                            message=f"Write a reason of at least {MIN_REASON_LENGTH} characters.",
                        )
                    ]
                )

            now = self._clock()
            decided = ManualReviewCase(
                case_id=review.case_id,
                application_id=review.application_id,
                reason_codes=review.reason_codes,
                non_overridable_reason_codes=review.non_overridable_reason_codes,
                status=ReviewStatus.DECIDED,
                decision=request.decision,
                reviewer_id=request.reviewer_id,
                override_reason=reason,
                decided_at=now,
            )
            new_status = _STATUS_AFTER[request.decision]
            audit = AuditRecord(
                application_id=state.application_id,
                idempotency_key=state.idempotency_key,
                input_snapshot_hash=state.input_snapshot_hash(),
                versions=state.versions,
                loop_count=state.loop_count,
                final_status=new_status,
                eligibility_outcome=state.eligibility.outcome if state.eligibility else None,
                reason_codes=review.reason_codes,
                reviewer_id=request.reviewer_id,
                override_reason=reason,
                created_at=now,
            )
            return state.model_copy(
                update={
                    "status": new_status,
                    "review": decided,
                    "audit_log": [*state.audit_log, audit],
                }
            ).with_event(at=now, component=COMPONENT, event=f"review_{request.decision.value}")

        self._repository.mutate(application_id, change)
        return self.get_case(case_id)

    # -- helpers ---------------------------------------------------------------

    @staticmethod
    def _application_id(case_id: str) -> str:
        application_id = application_id_for(case_id)
        if application_id is None:
            raise CaseNotFoundError
        return application_id

    def _load(self, case_id: str) -> GraphState:
        try:
            state = self._repository.get(self._application_id(case_id))
        except ApplicationNotFoundError as exc:
            raise CaseNotFoundError from exc
        if state.review is None:
            raise CaseNotFoundError
        return state

    @staticmethod
    def _opened_at(state: GraphState) -> datetime:
        opened = [e.at for e in state.timeline if e.event == "review_case_opened"]
        return opened[-1] if opened else state.timeline[-1].at

    def _summary(self, state: GraphState) -> CaseSummary:
        review = state.review
        assert review is not None
        return CaseSummary(
            case_id=review.case_id,
            application_id=state.application_id,
            applicant_name=state.extracted.full_name.value,
            status=state.status,
            recommendation=state.eligibility.outcome if state.eligibility else None,
            reason_codes=list(review.reason_codes),
            non_overridable_reason_codes=list(review.non_overridable_reason_codes),
            opened_at=self._opened_at(state),
            decided_at=review.decided_at,
        )

    def _detail(self, state: GraphState) -> CaseDetail:
        review = state.review
        assert review is not None
        eligibility = state.eligibility
        rules = [
            RuleOutcomeView(
                rule_id=o.rule_id,
                description=self._engine.descriptions.get(o.rule_id, ""),
                status=o.status,
                severity=o.severity,
                reason_code=o.reason_code,
                missing_fields=list(o.missing_fields),
            )
            for o in (eligibility.outcomes if eligibility else ())
        ]
        return CaseDetail(
            case_id=review.case_id,
            application_id=state.application_id,
            status=state.status,
            recommendation=eligibility.outcome if eligibility else None,
            comparison=build_comparison(state),
            rules=rules,
            reason_codes=list(review.reason_codes),
            non_overridable_reason_codes=list(review.non_overridable_reason_codes),
            can_approve=review.status is ReviewStatus.PENDING
            and not review.non_overridable_reason_codes,
            providers=list(state.verification.providers) if state.verification else [],
            timeline=list(state.timeline),
            versions=state.versions,
            input_snapshot_hash=state.input_snapshot_hash(),
            review=review,
            audit_log=list(state.audit_log),
        )
