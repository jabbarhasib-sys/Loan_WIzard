"""Turns applicant claims into verified facts by calling the providers.

The toolset is the only place that creates ``VerifiedFacts``. A fact is set from a
provider's answer, never copied from what the applicant typed, and a provider that
could not answer leaves the fact ``None`` so the rules engine fails closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, Decimal

from loan_wizard.schemas import (
    ConsentStatus,
    KycStatus,
    LivenessStatus,
    VerifiedFacts,
)
from loan_wizard.schemas.checks import ProviderResultView
from loan_wizard.verification.names import names_match
from loan_wizard.verification.simulated import (
    BureauProvider,
    FaceMatchProvider,
    IdentityProvider,
    IncomeProvider,
    SignalProvider,
    SyntheticSubject,
)

FACE_MATCH_THRESHOLD = 0.80
_PERCENT_PRECISION = Decimal("0.01")


@dataclass(frozen=True)
class VerificationOutput:
    facts: VerifiedFacts
    providers: tuple[ProviderResultView, ...]
    tool_versions: dict[str, str]
    bureau_snapshot_id: str


def _age(born: date, today: date) -> int:
    had_birthday = (today.month, today.day) >= (born.month, born.day)
    return today.year - born.year - (0 if had_birthday else 1)


def _mismatch_pct(declared: Decimal, verified: Decimal) -> Decimal | None:
    if declared <= 0:
        return None
    pct = abs(declared - verified) / declared * 100
    return pct.quantize(_PERCENT_PRECISION, rounding=ROUND_CEILING)  # round against the applicant


class VerificationToolset:
    def __init__(
        self,
        identity: IdentityProvider,
        face: FaceMatchProvider,
        bureau: BureauProvider,
        income: IncomeProvider,
        signals: SignalProvider,
    ) -> None:
        self._identity = identity
        self._face = face
        self._bureau = bureau
        self._income = income
        self._signals = signals

    def verify(
        self,
        subject: SyntheticSubject,
        consent_status: ConsentStatus | None,
        liveness_status: LivenessStatus | None,
        today: date,
    ) -> VerificationOutput:
        identity = self._identity.verify(subject)
        face = self._face.match(subject)
        bureau = self._bureau.fetch(subject)
        income = self._income.verify(subject)
        signals = self._signals.read(subject)

        if not (identity.pan_valid and identity.aadhaar_valid):
            kyc = KycStatus.FAILED
        elif face.score is None:
            kyc = KycStatus.PENDING
        else:
            kyc = KycStatus.VERIFIED if face.score >= FACE_MATCH_THRESHOLD else KycStatus.FAILED

        facts = VerifiedFacts(
            age=_age(identity.date_of_birth, today),
            region=identity.region,
            employment_type=income.employment_type,
            consent_status=consent_status,
            kyc_status=kyc,
            liveness_status=liveness_status,
            spoof_detected=face.spoof_detected,
            face_match_score=face.score,
            geo_match=signals.geo_match,
            pan_name_match=names_match(subject.claimed_name, identity.registered_name),
            device_risk=signals.device_risk,
            bureau_score=bureau.score,
            verified_monthly_income=income.verified_monthly_income,
            income_mismatch_pct=_mismatch_pct(
                subject.declared_monthly_income, income.verified_monthly_income
            ),
            existing_monthly_obligations=bureau.existing_monthly_obligations,
        )
        providers = (
            ProviderResultView(
                name="Identity (PAN and Aadhaar)",
                version=identity.version,
                summary={
                    "registered_name": identity.registered_name,
                    "pan": "valid" if identity.pan_valid else "invalid",
                    "aadhaar": "valid" if identity.aadhaar_valid else "invalid",
                },
            ),
            ProviderResultView(
                name="Face match",
                version=face.version,
                summary={
                    "match_score": "inconclusive" if face.score is None else f"{face.score:.2f}",
                    "spoof_signal": "detected" if face.spoof_detected else "none",
                },
            ),
            ProviderResultView(
                name="Credit bureau",
                version=bureau.version,
                summary={
                    "score": "no record" if bureau.score is None else str(bureau.score),
                    "monthly_obligations": str(bureau.existing_monthly_obligations),
                    "snapshot": bureau.snapshot_id,
                },
            ),
            ProviderResultView(
                name="Income",
                version=income.version,
                summary={"verified_monthly_income": str(income.verified_monthly_income)},
            ),
            ProviderResultView(
                name="Location and device",
                version=signals.version,
                summary={
                    "geo_match": "yes" if signals.geo_match else "no",
                    "device_risk": f"{signals.device_risk:.2f}",
                },
            ),
        )
        return VerificationOutput(
            facts=facts,
            providers=providers,
            tool_versions={
                "identity": identity.version,
                "face_match": face.version,
                "income": income.version,
                "signals": signals.version,
            },
            bureau_snapshot_id=bureau.snapshot_id,
        )
