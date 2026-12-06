from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from loan_wizard.hashing import sha256_hex
from loan_wizard.rules import open_review_case, reviewer_may_override
from loan_wizard.schemas import (
    ApplicationStatus,
    AuditRecord,
    ConsentResult,
    ConsentStatus,
    ExtractedApplication,
    ExtractedField,
    GraphState,
    InputMode,
    KycStatus,
    Language,
    LivenessStatus,
    ManualReviewCase,
    ReviewDecision,
    ReviewStatus,
    VersionManifest,
)
from tests.conftest import NOW


class TestReviewerOverridePolicy:
    def test_judgement_call_failures_are_overridable(self, engine, clean_facts):
        result = engine.evaluate_eligibility(clean_facts.model_copy(update={"geo_match": False}))
        assert reviewer_may_override(result)

    @pytest.mark.parametrize(
        "update",
        [
            {"consent_status": ConsentStatus.UNCLEAR},
            {"kyc_status": KycStatus.FAILED},
            {"liveness_status": LivenessStatus.FAILED},
            {"age": 18},
            {"spoof_detected": True},
        ],
    )
    def test_hard_and_evidence_failures_are_not(self, engine, clean_facts, update):
        result = engine.evaluate_eligibility(clean_facts.model_copy(update=update))
        assert not reviewer_may_override(result)

    def test_review_flag_alongside_hard_failure_is_not_overridable(self, engine, clean_facts):
        facts = clean_facts.model_copy(update={"geo_match": False, "age": 18})
        assert not reviewer_may_override(engine.evaluate_eligibility(facts))

    def test_opened_case_carries_non_overridable_codes(self, engine, clean_facts):
        facts = clean_facts.model_copy(update={"geo_match": False, "age": 18})
        case = open_review_case("c1", "app1", engine.evaluate_eligibility(facts))
        assert case.non_overridable_reason_codes == ("AGE_BELOW_MIN",)


class TestManualReviewCaseInvariants:
    def decided(self, **overrides):
        base = {
            "case_id": "c1",
            "application_id": "a1",
            "reason_codes": ("GEO_MISMATCH",),
            "status": ReviewStatus.DECIDED,
            "decision": ReviewDecision.APPROVE,
            "reviewer_id": "officer-7",
            "override_reason": "Address verified by phone call",
            "decided_at": NOW,
        }
        return ManualReviewCase(**(base | overrides))

    def test_valid_approval(self):
        assert self.decided().decision is ReviewDecision.APPROVE

    def test_approval_needs_a_reason(self):
        with pytest.raises(ValidationError, match="override_reason"):
            self.decided(override_reason=None)

    def test_cannot_approve_non_overridable_case(self):
        with pytest.raises(ValidationError, match="non-overridable"):
            self.decided(non_overridable_reason_codes=("KYC_FAILED",))

    def test_rejection_of_non_overridable_case_is_allowed(self):
        case = self.decided(
            non_overridable_reason_codes=("KYC_FAILED",),
            decision=ReviewDecision.REJECT,
            override_reason=None,
        )
        assert case.decision is ReviewDecision.REJECT

    def test_decided_case_needs_reviewer(self):
        with pytest.raises(ValidationError, match="reviewer_id"):
            self.decided(reviewer_id=None)

    def test_pending_case_cannot_carry_a_decision(self):
        with pytest.raises(ValidationError, match="pending"):
            ManualReviewCase(
                case_id="c", application_id="a", reason_codes=(), decision=ReviewDecision.APPROVE
            )


class TestExtraction:
    def test_reask_list_covers_missing_and_low_confidence(self):
        extracted = ExtractedApplication(
            full_name=ExtractedField[str](value="Asha Rao", confidence=0.97),
            monthly_income=ExtractedField[Decimal](value=Decimal("50000"), confidence=0.55),
        )
        needing = extracted.fields_needing_reask(0.8)
        assert "full_name" not in needing
        assert "monthly_income" in needing  # low confidence
        assert "loan_purpose" in needing  # missing

    def test_confidence_is_bounded(self):
        with pytest.raises(ValidationError):
            ExtractedField[str](value="x", confidence=1.5)


class TestConsent:
    def consent(self, status, attempts):
        return ConsentResult(
            status=status,
            language=Language.HINGLISH,
            input_mode=InputMode.VOICE,
            script_version="consent-v1",
            classifier_version="clf-1",
            attempts=attempts,
            transcript_segment="haan, theek hai",
            asr_confidence=0.9,
            captured_at=NOW,
        )

    def test_unclear_twice_needs_manual_review(self):
        assert self.consent(ConsentStatus.UNCLEAR, 2).needs_manual_review

    def test_unclear_once_is_just_a_reask(self):
        assert not self.consent(ConsentStatus.UNCLEAR, 1).needs_manual_review

    def test_granted_never_needs_review(self):
        assert not self.consent(ConsentStatus.GRANTED, 2).needs_manual_review

    def test_timestamp_must_be_timezone_aware(self):
        with pytest.raises(ValidationError):
            ConsentResult(
                status=ConsentStatus.GRANTED,
                language=Language.ENGLISH,
                input_mode=InputMode.TEXT,
                script_version="v1",
                classifier_version="c1",
                attempts=1,
                transcript_segment="yes",
                asr_confidence=0.9,
                captured_at=datetime(2026, 10, 12, 9, 0),
            )


class TestGraphStateAndAudit:
    def test_defaults(self):
        state = GraphState(application_id="a1", idempotency_key="k1")
        assert state.status is ApplicationStatus.IN_PROGRESS
        assert not state.pricing_loops_exhausted

    def test_pricing_loop_cap(self):
        state = GraphState(
            application_id="a1", idempotency_key="k1", loop_count=3, max_pricing_loops=3
        )
        assert state.pricing_loops_exhausted

    def test_snapshot_hash_tracks_inputs_only(self, clean_facts):
        a = GraphState(application_id="a1", idempotency_key="k1", verified_facts=clean_facts)
        b = GraphState(application_id="a2", idempotency_key="k2", verified_facts=clean_facts)
        c = GraphState(
            application_id="a1",
            idempotency_key="k1",
            verified_facts=clean_facts.model_copy(update={"age": 31}),
        )
        assert a.input_snapshot_hash() == b.input_snapshot_hash()
        assert a.input_snapshot_hash() != c.input_snapshot_hash()

    def test_state_round_trips_through_json(self, engine, clean_facts):
        state = GraphState(
            application_id="a1",
            idempotency_key="k1",
            verified_facts=clean_facts,
            eligibility=engine.evaluate_eligibility(clean_facts),
        )
        restored = GraphState.model_validate_json(state.model_dump_json())
        assert restored.eligibility == state.eligibility
        assert restored.input_snapshot_hash() == state.input_snapshot_hash()

    def test_audit_record_is_immutable(self):
        record = AuditRecord(
            application_id="a1",
            idempotency_key="k1",
            input_snapshot_hash=sha256_hex({"a": 1}),
            versions=VersionManifest(rules_version="1.0.0+abc"),
            loop_count=0,
            final_status=ApplicationStatus.REJECTED,
            created_at=datetime(2026, 10, 12, tzinfo=UTC),
        )
        with pytest.raises(ValidationError):
            record.loop_count = 5
