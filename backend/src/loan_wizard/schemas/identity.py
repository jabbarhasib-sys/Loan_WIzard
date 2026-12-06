"""Synthetic identity intake (Slice 4).

The demo accepts only reserved test values so a real PAN or Aadhaar number can never
be entered by accident, and it keeps neither number: only masked forms, the scenario
the PAN letter selects, and a non-reversible seed are stored.

Synthetic PAN: ``TST`` + entity letter + scenario letter + 4 digits + check letter,
for example ``TSTPC1234X`` (scenario letter ``C`` = clean).
Synthetic Aadhaar: 12 digits starting with 0 or 1. Real numbers never start with 0 or 1.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

from loan_wizard.hashing import sha256_hex
from loan_wizard.schemas.base import ResponseModel


class Scenario(StrEnum):
    CLEAN = "clean"
    NAME_MISMATCH = "name_mismatch"
    LOW_BUREAU = "low_bureau"
    INCOME_MISMATCH = "income_mismatch"
    SPOOF = "spoof"
    THIN_FILE = "thin_file"
    GEO_MISMATCH = "geo_mismatch"
    DEVICE_ELEVATED = "device_elevated"
    DEVICE_BLOCKED = "device_blocked"
    FACE_MISMATCH = "face_mismatch"
    FACE_INCONCLUSIVE = "face_inconclusive"


SCENARIO_LETTERS: dict[str, Scenario] = {
    "C": Scenario.CLEAN,
    "N": Scenario.NAME_MISMATCH,
    "L": Scenario.LOW_BUREAU,
    "M": Scenario.INCOME_MISMATCH,
    "S": Scenario.SPOOF,
    "T": Scenario.THIN_FILE,
    "G": Scenario.GEO_MISMATCH,
    "D": Scenario.DEVICE_ELEVATED,
    "B": Scenario.DEVICE_BLOCKED,
    "F": Scenario.FACE_MISMATCH,
    "R": Scenario.FACE_INCONCLUSIVE,
}

_PAN_SHAPE = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")
_SYNTHETIC_PAN = re.compile(r"^TST[ABCFGHLJPT][A-Z]\d{4}[A-Z]$")
_AADHAAR_SHAPE = re.compile(r"^\d{12}$")
_STATE_CODE = re.compile(r"^[A-Z]{2}$")


def normalise_pan(value: str) -> str:
    pan = value.replace(" ", "").upper()
    if not _PAN_SHAPE.match(pan):
        raise ValueError("Enter a PAN in the format ABCDE1234F.")
    if not _SYNTHETIC_PAN.match(pan):
        raise ValueError(
            "This demo accepts only synthetic PANs that start with TST. Do not enter a real PAN."
        )
    if pan[4] not in SCENARIO_LETTERS:
        raise ValueError("Unknown demo scenario letter in the PAN. See the scenario list.")
    return pan


def normalise_aadhaar(value: str) -> str:
    digits = value.replace(" ", "").replace("-", "")
    if not _AADHAAR_SHAPE.match(digits):
        raise ValueError("Enter a 12-digit Aadhaar number.")
    if digits[0] not in "01":
        raise ValueError(
            "This demo accepts only synthetic Aadhaar numbers that start with 0 or 1. "
            "Do not enter a real number."
        )
    return digits


def check_date_of_birth(value: date) -> date:
    if value < date(1900, 1, 1) or value > datetime.now(UTC).date():
        raise ValueError("Enter a valid date of birth.")
    return value


def normalise_region(value: str) -> str:
    code = value.strip().upper()
    if not _STATE_CODE.match(code):
        raise ValueError("Enter a two-letter state code, for example KA.")
    return code


SyntheticPan = Annotated[str, AfterValidator(normalise_pan)]
SyntheticAadhaar = Annotated[str, AfterValidator(normalise_aadhaar)]
DateOfBirth = Annotated[date, AfterValidator(check_date_of_birth)]
StateCode = Annotated[str, AfterValidator(normalise_region)]


class IdentitySubmission(BaseModel):
    """Request body. The full numbers live only inside this object, never in storage."""

    # hide_input_in_errors: pydantic otherwise prints the rejected value in str(error).
    model_config = ConfigDict(extra="forbid", repr=False, hide_input_in_errors=True)

    pan: SyntheticPan
    aadhaar: SyntheticAadhaar
    date_of_birth: DateOfBirth
    region: StateCode

    def __repr__(self) -> str:  # keep full numbers out of logs and tracebacks
        return "IdentitySubmission(<redacted>)"


class IdentityClaim(BaseModel):
    """What is kept: masked numbers, the scenario and a seed. Never a full number."""

    model_config = ConfigDict(frozen=True)

    pan_masked: str
    aadhaar_last4: str
    date_of_birth: date
    region: str
    scenario: Scenario
    seed: int


class IdentitySummary(ResponseModel):
    pan_masked: str
    aadhaar_masked: str
    date_of_birth: date
    region: str
    provider: str = "simulated"


def claim_from_submission(submission: IdentitySubmission) -> IdentityClaim:
    """Keep only what later steps need. The full numbers are dropped here."""
    pan, aadhaar = submission.pan, submission.aadhaar
    return IdentityClaim(
        pan_masked=f"{pan[:3]}******{pan[-1]}",
        aadhaar_last4=aadhaar[-4:],
        date_of_birth=submission.date_of_birth,
        region=submission.region,
        scenario=SCENARIO_LETTERS[pan[4]],
        seed=int(sha256_hex(pan)[:8], 16),
    )


def summary_from_claim(claim: IdentityClaim) -> IdentitySummary:
    return IdentitySummary(
        pan_masked=claim.pan_masked,
        aadhaar_masked=f"XXXX XXXX {claim.aadhaar_last4}",
        date_of_birth=claim.date_of_birth,
        region=claim.region,
    )
