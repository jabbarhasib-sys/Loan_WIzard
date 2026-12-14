"""What happens at submit: verify the claims, run the eligibility rules, route the case.

The pipeline never approves or rejects anyone. Its output is a *recommendation* (the
eligibility ``StageResult``) and, unless data must be collected again, a pending
review case for a person to decide.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from loan_wizard.hashing import sha256_hex
from loan_wizard.rules import RulesEngine, open_review_case
from loan_wizard.rules.pricing import run_pricing_loop, score_risk
from loan_wizard.schemas import ApplicationStatus, GraphState
from loan_wizard.schemas.checks import VerificationRecord
from loan_wizard.schemas.onboarding import FieldError
from loan_wizard.schemas.rule_results import Outcome, StageResult
from loan_wizard.verification.simulated import SyntheticSubject
from loan_wizard.verification.toolset import VerificationToolset

COMPONENT = "verification"

# What to tell the applicant, and which step to send them to, for each fixable failure.
_RECOLLECT_GUIDANCE: dict[str, tuple[str, str]] = {
    "CONSENT_NOT_CONFIRMED": ("consent", "Your consent needs to be confirmed again."),
    "LIVENESS_NOT_PASSED": ("liveness", "The liveness check needs to be completed again."),
    "KYC_INCOMPLETE": (
        "identity",
        "We could not complete the identity match. Check your identity details and submit again.",
    ),
    "DATA_MISSING": (
        "identity",
        "Some checks could not be completed. Check your identity details and submit again.",
    ),
}


def case_id_for(application_id: str) -> str:
    return f"case_{application_id.removeprefix('app_')}"


def application_id_for(case_id: str) -> str | None:
    if not case_id.startswith("case_"):
        return None
    return f"app_{case_id.removeprefix('case_')}"


def recollect_problems(result: StageResult | None) -> list[FieldError]:
    """Applicant-safe messages for a RECOLLECT outcome. Never reveals fraud signals."""
    codes = result.blocking_reason_codes if result else ()
    seen: dict[str, str] = {}
    for code in codes:
        step, message = _RECOLLECT_GUIDANCE.get(code, _RECOLLECT_GUIDANCE["DATA_MISSING"])
        seen.setdefault(step, message)
    return [FieldError(field=step, code="recollect", message=text) for step, text in seen.items()]


class SubmissionPipeline:
    def __init__(
        self,
        toolset: VerificationToolset,
        engine: RulesEngine,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._toolset = toolset
        self._engine = engine
        self._clock = clock

    def run(self, state: GraphState) -> GraphState:
        state = self._verify(state)
        eligibility = self._engine.evaluate_eligibility(state.verified_facts)
        now = self._clock()
        state = state.model_copy(
            update={
                "eligibility": eligibility,
                "versions": state.versions.model_copy(
                    update={"rules_version": eligibility.rules_version}
                ),
            }
        ).with_event(
            at=now,
            component="rules",
            event="eligibility_evaluated",
            reason_codes=eligibility.reason_codes,
        )

        if eligibility.outcome is Outcome.RECOLLECT:
            return state.with_event(
                at=now,
                component=COMPONENT,
                event="recollect_requested",
                reason_codes=eligibility.blocking_reason_codes,
            )

        # For all other outcomes (PASS, MANUAL_REVIEW, REJECT, RETRY_PRICING),
        # continue to risk scoring, pricing, and review case creation.
        # Even hard rejections get a review case for human oversight.

        # Run risk scoring
        risk_result = score_risk(state.verified_facts)
        now = self._clock()
        state = state.model_copy(
            update={
                "risk": risk_result,
                "versions": state.versions.model_copy(
                    update={
                        "model_version": risk_result.model_version,
                        "risk_band_thresholds_version": risk_result.thresholds_version,
                    }
                ),
            }
        ).with_event(
            at=now,
            component="risk",
            event="risk_scored",
            reason_codes=risk_result.reason_codes,
        )

        # Run pricing loop
        requested_amount = state.extracted.requested_amount.value
        requested_tenure = state.extracted.requested_tenure_months.value
        if requested_amount is None or requested_tenure is None:
            # Should not happen - submission gating should catch this
            raise RuntimeError("Missing requested amount or tenure")

        pricing_result = run_pricing_loop(
            risk_result,
            state.verified_facts,
            requested_amount,
            requested_tenure,
            self._engine._params,
            self._engine,
            max_loops=state.max_pricing_loops,
        )
        now = self._clock()
        state = state.model_copy(
            update={
                "pricing": pricing_result,
                "versions": state.versions.model_copy(
                    update={"pricing_version": pricing_result.pricing_version}
                ),
            }
        ).with_event(at=now, component="pricing", event="pricing_completed", reason_codes=())

        # If no offer could be priced, still create a review case but flag it
        if not pricing_result.offers:
            case_id = case_id_for(state.application_id)
            case = open_review_case(case_id, state.application_id, eligibility)
            return state.model_copy(
                update={
                    "status": ApplicationStatus.MANUAL_REVIEW,
                    "review": case,
                }
            ).with_event(
                at=now,
                component="pricing",
                event="pricing_failed_manual_review",
                reason_codes=("PRICING_FAILED",),
            )

        # Create proposed offer and record final affordability result
        proposed_offer = pricing_result.offers[0]
        affordability = self._engine.evaluate_affordability(state.verified_facts, proposed_offer)
        state = state.model_copy(
            update={"proposed_offer": proposed_offer, "affordability": affordability}
        ).with_event(at=now, component="pricing", event="offer_proposed")

        case_id = case_id_for(state.application_id)
        case = open_review_case(case_id, state.application_id, eligibility)
        return state.model_copy(
            update={"status": ApplicationStatus.MANUAL_REVIEW, "review": case}
        ).with_event(at=now, component="review", event="review_case_opened")

    def _verify(self, state: GraphState) -> GraphState:
        extracted, identity = state.extracted, state.identity
        if (
            identity is None
            or extracted.full_name.value is None
            or extracted.monthly_income.value is None
            or extracted.employment_type.value is None
        ):
            raise RuntimeError("submission gating should have blocked an incomplete application")

        now = self._clock()
        today = now.date()
        consent_status = state.consent.status if state.consent else None
        liveness_status = state.liveness.status if state.liveness else None
        inputs_hash = sha256_hex(
            {
                "name": extracted.full_name.value,
                "income": extracted.monthly_income.value,
                "employment": extracted.employment_type.value,
                "identity": identity,
                "consent": consent_status,
                "liveness": liveness_status,
                "as_of": today,
            }
        )
        if state.verification is not None and state.verification.inputs_hash == inputs_hash:
            return state  # same inputs, same day: the stored result stands

        subject = SyntheticSubject(
            scenario=identity.scenario,
            seed=identity.seed,
            claimed_name=extracted.full_name.value,
            employment_type=extracted.employment_type.value,
            declared_monthly_income=extracted.monthly_income.value,
            date_of_birth=identity.date_of_birth,
            region=identity.region,
        )
        output = self._toolset.verify(subject, consent_status, liveness_status, today)
        versions = state.versions.model_copy(
            update={
                "kyc_tool_versions": output.tool_versions,
                "bureau_mock_snapshot_id": output.bureau_snapshot_id,
                "consent_script_version": state.consent.script_version if state.consent else None,
            }
        )
        return state.model_copy(
            update={
                "verified_facts": output.facts,
                "verification": VerificationRecord(
                    inputs_hash=inputs_hash, as_of=today, providers=output.providers
                ),
                "versions": versions,
            }
        ).with_event(at=now, component=COMPONENT, event="verification_completed")
