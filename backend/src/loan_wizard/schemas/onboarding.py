"""HTTP contracts for borrower onboarding (Slice 2).

Everything here describes *applicant claims* typed into a demo form. None of it is
verified, and nothing in these contracts can carry a lending decision.
"""

from __future__ import annotations

import unicodedata
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from loan_wizard.schemas.base import ResponseModel
from loan_wizard.schemas.enums import ApplicationStatus, EmploymentType
from loan_wizard.schemas.identity import IdentitySummary
from loan_wizard.schemas.verification import VerificationSummary

DEMO_NOTICE = "Synthetic demo. Use fictional details only. Nothing entered here is verified."

_NAME_PUNCTUATION = frozenset(" .'-")


def _normalise_name(value: str) -> str:
    """Collapse whitespace and accept letters from any script.

    Category ``M`` (marks) is allowed so Devanagari and Kannada vowel signs, which
    ``str.isalpha`` rejects, are valid.
    """
    collapsed = " ".join(value.split())
    if len(collapsed) < 2:
        raise ValueError("Enter your full name (at least 2 characters).")
    if not all(
        unicodedata.category(c)[0] in {"L", "M"} or c in _NAME_PUNCTUATION for c in collapsed
    ):
        raise ValueError("Use letters, spaces, apostrophes, hyphens and full stops only.")
    return collapsed


# Input sanity bounds only. Lending limits live in the policy ruleset, which is the
# single place that decides eligibility and affordability.
FullName = Annotated[str, StringConstraints(max_length=100), AfterValidator(_normalise_name)]
Money = Annotated[Decimal, Field(gt=0, le=100_000_000, max_digits=12, decimal_places=2)]
TenureMonths = Annotated[int, Field(ge=1, le=120)]
LoanPurpose = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


class ApplicationFieldsUpdate(BaseModel):
    """Partial update. Omitted fields are untouched; an explicit ``null`` clears one."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName | None = None
    employment_type: EmploymentType | None = None
    monthly_income: Money | None = None
    requested_amount: Money | None = None
    requested_tenure_months: TenureMonths | None = None
    loan_purpose: LoanPurpose | None = None

    @model_validator(mode="after")
    def _require_at_least_one_field(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update.")
        return self


class ApplicationFields(ResponseModel):
    full_name: str | None = None
    employment_type: EmploymentType | None = None
    monthly_income: Decimal | None = None
    requested_amount: Decimal | None = None
    requested_tenure_months: int | None = None
    loan_purpose: str | None = None


class ApplicationView(ResponseModel):
    application_id: str
    status: ApplicationStatus
    fields: ApplicationFields
    missing_required_fields: list[str]
    verification: VerificationSummary
    identity: IdentitySummary | None = None
    can_submit: bool
    provenance: Literal["applicant_claim"] = "applicant_claim"
    notice: str = DEMO_NOTICE
    created_at: AwareDatetime
    updated_at: AwareDatetime


class SubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    demo_acknowledged: bool


class SubmitResponse(ResponseModel):
    application_id: str
    status: ApplicationStatus
    message: str
    next_steps: list[str]
    # Submission never decides anything. A person (or, later, the rules engine and
    # a human reviewer) does that after verification, outside this endpoint.
    decision_made: Literal[False] = False


class FieldError(ResponseModel):
    field: str | None
    code: str
    message: str


class ApiError(ResponseModel):
    code: str
    message: str
    field_errors: list[FieldError] = Field(default_factory=list)
