"""Simulated verification providers.

Every provider here is deterministic and labelled ``provider="simulated"``. They do
not look at documents, faces or accounts. Their output is chosen by the *scenario*
that the synthetic PAN selects (see ``schemas/identity.py``) plus a seed taken from
the PAN digits, so the same input always gives the same answer. A real provider
implements the same Protocol and replaces these without touching the toolset.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from loan_wizard.hashing import sha256_hex
from loan_wizard.schemas import EmploymentType
from loan_wizard.schemas.identity import Scenario

IDENTITY_VERSION = "sim-identity-1.0.0"
FACE_VERSION = "sim-face-1.0.0"
BUREAU_VERSION = "sim-bureau-1.0.0"
INCOME_VERSION = "sim-income-1.0.0"
SIGNALS_VERSION = "sim-signals-1.0.0"

MISMATCHED_REGISTERED_NAME = "Rohan Verma"
_CENTS = Decimal("0.01")


class SyntheticSubject(BaseModel):
    """What a provider is given: claims plus the scenario. Never an ID number."""

    model_config = ConfigDict(frozen=True)

    scenario: Scenario
    seed: int
    claimed_name: str
    employment_type: EmploymentType
    declared_monthly_income: Decimal
    date_of_birth: date
    region: str


class _Result(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: Literal["simulated"] = "simulated"
    version: str


class IdentityResult(_Result):
    registered_name: str
    pan_valid: bool
    aadhaar_valid: bool
    date_of_birth: date
    region: str


class FaceMatchResult(_Result):
    score: float | None  # None = the match was inconclusive (e.g. poor image)
    spoof_detected: bool


class BureauReport(_Result):
    snapshot_id: str
    score: int | None  # None = no bureau record (thin file)
    existing_monthly_obligations: Decimal


class IncomeResult(_Result):
    verified_monthly_income: Decimal
    employment_type: EmploymentType


class SignalResult(_Result):
    geo_match: bool
    device_risk: float


class IdentityProvider(Protocol):
    def verify(self, subject: SyntheticSubject) -> IdentityResult: ...


class FaceMatchProvider(Protocol):
    def match(self, subject: SyntheticSubject) -> FaceMatchResult: ...


class BureauProvider(Protocol):
    def fetch(self, subject: SyntheticSubject) -> BureauReport: ...


class IncomeProvider(Protocol):
    def verify(self, subject: SyntheticSubject) -> IncomeResult: ...


class SignalProvider(Protocol):
    def read(self, subject: SyntheticSubject) -> SignalResult: ...


class SimulatedIdentityProvider:
    def verify(self, subject: SyntheticSubject) -> IdentityResult:
        registered = (
            MISMATCHED_REGISTERED_NAME
            if subject.scenario is Scenario.NAME_MISMATCH
            else subject.claimed_name
        )
        return IdentityResult(
            version=IDENTITY_VERSION,
            registered_name=registered,
            pan_valid=True,
            aadhaar_valid=True,
            date_of_birth=subject.date_of_birth,
            region=subject.region,
        )


class SimulatedFaceMatchProvider:
    def match(self, subject: SyntheticSubject) -> FaceMatchResult:
        match subject.scenario:
            case Scenario.SPOOF:
                return FaceMatchResult(version=FACE_VERSION, score=0.91, spoof_detected=True)
            case Scenario.FACE_MISMATCH:
                return FaceMatchResult(version=FACE_VERSION, score=0.42, spoof_detected=False)
            case Scenario.FACE_INCONCLUSIVE:
                return FaceMatchResult(version=FACE_VERSION, score=None, spoof_detected=False)
            case _:
                score = 0.90 + (subject.seed % 10) / 100  # 0.90 to 0.99
                return FaceMatchResult(version=FACE_VERSION, score=score, spoof_detected=False)


class SimulatedBureauProvider:
    def fetch(self, subject: SyntheticSubject) -> BureauReport:
        snapshot = f"bureau-sim-1.0.0-{sha256_hex([subject.scenario, subject.seed])[:10]}"
        match subject.scenario:
            case Scenario.THIN_FILE:
                score, obligations = None, Decimal(0)
            case Scenario.LOW_BUREAU:
                score, obligations = 580 + subject.seed % 60, Decimal(subject.seed % 10 * 1000)
            case _:
                score, obligations = 700 + subject.seed % 100, Decimal(subject.seed % 10 * 1000)
        return BureauReport(
            version=BUREAU_VERSION,
            snapshot_id=snapshot,
            score=score,
            existing_monthly_obligations=obligations,
        )


class SimulatedIncomeProvider:
    def verify(self, subject: SyntheticSubject) -> IncomeResult:
        declared = subject.declared_monthly_income
        verified = declared
        if subject.scenario is Scenario.INCOME_MISMATCH:
            verified = (declared * Decimal("0.6")).quantize(_CENTS, rounding=ROUND_HALF_UP)
        return IncomeResult(
            version=INCOME_VERSION,
            verified_monthly_income=verified,
            employment_type=subject.employment_type,
        )


class SimulatedSignalProvider:
    def read(self, subject: SyntheticSubject) -> SignalResult:
        geo_match = subject.scenario is not Scenario.GEO_MISMATCH
        match subject.scenario:
            case Scenario.DEVICE_ELEVATED:
                risk = 0.70
            case Scenario.DEVICE_BLOCKED:
                risk = 0.95
            case _:
                risk = (subject.seed % 30) / 100  # 0.00 to 0.29
        return SignalResult(version=SIGNALS_VERSION, geo_match=geo_match, device_risk=risk)
