"""Claims versus verified facts, side by side, for the reviewer."""

from __future__ import annotations

from decimal import Decimal

from loan_wizard.schemas import GraphState
from loan_wizard.schemas.admin import ComparisonRow

# Display only: how close two incomes must be to show as "match". The policy threshold
# that actually triggers review lives in the ruleset (INCOME_MISMATCH).
INCOME_MATCH_TOLERANCE_PCT = Decimal("5")


def _text(value: object) -> str | None:
    return None if value is None else str(getattr(value, "value", value))


def build_comparison(state: GraphState) -> list[ComparisonRow]:
    extracted, facts, identity = state.extracted, state.verified_facts, state.identity
    registered_name = None
    if state.verification:
        for provider in state.verification.providers:
            registered_name = provider.summary.get("registered_name", registered_name)

    income_match = "unverified"
    if facts.income_mismatch_pct is not None:
        within = facts.income_mismatch_pct <= INCOME_MATCH_TOLERANCE_PCT
        income_match = "match" if within else "mismatch"

    def same(claimed: object, verified: object) -> str:
        if verified is None:
            return "unverified"
        return "match" if _text(claimed) == _text(verified) else "mismatch"

    return [
        ComparisonRow(
            field="full_name",
            label="Name (claimed vs on PAN)",
            claimed=extracted.full_name.value,
            verified=registered_name,
            match="unverified"
            if facts.pan_name_match is None
            else ("match" if facts.pan_name_match else "mismatch"),
        ),
        ComparisonRow(
            field="monthly_income",
            label="Monthly income",
            claimed=_text(extracted.monthly_income.value),
            verified=_text(facts.verified_monthly_income),
            match=income_match,  # type: ignore[arg-type]
        ),
        ComparisonRow(
            field="employment_type",
            label="Employment type",
            claimed=_text(extracted.employment_type.value),
            verified=_text(facts.employment_type),
            match=same(extracted.employment_type.value, facts.employment_type),  # type: ignore[arg-type]
        ),
        ComparisonRow(
            field="age",
            label="Date of birth and age",
            claimed=_text(identity.date_of_birth) if identity else None,
            verified=None if facts.age is None else f"{facts.age} years old",
            match="unverified" if facts.age is None else "match",
        ),
        ComparisonRow(
            field="region",
            label="State",
            claimed=identity.region if identity else None,
            verified=facts.region,
            match=same(identity.region if identity else None, facts.region),  # type: ignore[arg-type]
        ),
    ]
