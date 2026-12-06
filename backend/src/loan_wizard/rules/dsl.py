"""Rule definition language.

A rule states a *requirement*: the ``condition`` must hold, otherwise the rule
fails with its ``reason_code`` and ``severity``. Conditions are data (YAML), never
code, so every decision is traceable to a versioned file.

    condition:
      all:
        - {field: facts.age, op: gte, ref: params.min_age}
        - {field: facts.age, op: lte, ref: params.max_age}
"""

from __future__ import annotations

from collections.abc import Iterator
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from loan_wizard.schemas.facts import VerifiedFacts
from loan_wizard.schemas.outputs import Affordability, OfferTerms
from loan_wizard.schemas.rule_results import Severity, Stage

Scalar = str | int | float | bool
Operand = Scalar | list[Scalar]

_STAGE_PREFIX = {Stage.ELIGIBILITY: "ELG", Stage.AFFORDABILITY: "AFF"}

# Eligibility runs before pricing, so it can only see verified facts. Letting it
# reference the offer would reintroduce the circular dependency (FOIR needs EMI,
# EMI needs pricing, pricing needs eligibility).
_ALLOWED_ROOTS: dict[Stage, dict[str, set[str]]] = {
    Stage.ELIGIBILITY: {"facts": set(VerifiedFacts.model_fields)},
    Stage.AFFORDABILITY: {
        "facts": set(VerifiedFacts.model_fields),
        "offer": set(OfferTerms.model_fields),
        "affordability": set(Affordability.model_fields),
    },
}


class Op(StrEnum):
    EQ = "eq"
    NE = "ne"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    IN = "in"
    NOT_IN = "not_in"


class _Node(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Comparison(_Node):
    field: str = Field(pattern=r"^(facts|offer|affordability)\.[a-z_]+$")
    op: Op
    value: Operand | None = None
    ref: str | None = Field(default=None, pattern=r"^params\.[a-z_]+$")

    @model_validator(mode="after")
    def _check_operand(self) -> Self:
        if (self.value is None) == (self.ref is None):
            raise ValueError(f"{self.field}: provide exactly one of 'value' or 'ref'")
        is_membership = self.op in {Op.IN, Op.NOT_IN}
        if is_membership and self.value is not None and not isinstance(self.value, list):
            raise ValueError(f"{self.field}: '{self.op}' needs a list value")
        return self


class AllOf(_Node):
    all_of: tuple[Condition, ...] = Field(alias="all", min_length=1)


class AnyOf(_Node):
    any_of: tuple[Condition, ...] = Field(alias="any", min_length=1)


class Not(_Node):
    negated: Condition = Field(alias="not")


Condition = Comparison | AllOf | AnyOf | Not

for _model in (AllOf, AnyOf, Not):
    _model.model_rebuild()


def iter_comparisons(condition: Condition) -> Iterator[Comparison]:
    match condition:
        case Comparison():
            yield condition
        case AllOf():
            for child in condition.all_of:
                yield from iter_comparisons(child)
        case AnyOf():
            for child in condition.any_of:
                yield from iter_comparisons(child)
        case Not():
            yield from iter_comparisons(condition.negated)


class Rule(_Node):
    id: str = Field(pattern=r"^(ELG|AFF)-\d{3}$")
    stage: Stage
    description: str = Field(min_length=1)
    condition: Condition
    severity: Severity
    reason_code: str = Field(pattern=r"^[A-Z][A-Z0-9_]+$")
    # What a failure to *evaluate* (missing verified data) demands. Fail closed by
    # default: ask for the data again.
    on_missing_severity: Severity = Severity.RECOLLECT

    @model_validator(mode="after")
    def _check_id_matches_stage(self) -> Self:
        expected = _STAGE_PREFIX[self.stage]
        if not self.id.startswith(expected):
            raise ValueError(f"{self.id}: {self.stage.value} rules must use the {expected}- prefix")
        return self


class RuleSet(_Node):
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    description: str = ""
    parameters: dict[str, Operand]
    rules: tuple[Rule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_references(self) -> Self:
        ids = [rule.id for rule in self.rules]
        duplicates = {i for i in ids if ids.count(i) > 1}
        if duplicates:
            raise ValueError(f"duplicate rule ids: {sorted(duplicates)}")

        for rule in self.rules:
            allowed = _ALLOWED_ROOTS[rule.stage]
            for comparison in iter_comparisons(rule.condition):
                root, _, leaf = comparison.field.partition(".")
                if root not in allowed:
                    raise ValueError(
                        f"{rule.id}: {rule.stage.value} rules cannot reference '{root}.*'"
                    )
                if leaf not in allowed[root]:
                    raise ValueError(f"{rule.id}: unknown field '{comparison.field}'")
                if comparison.ref is not None:
                    key = comparison.ref.removeprefix("params.")
                    if key not in self.parameters:
                        raise ValueError(f"{rule.id}: unknown parameter '{comparison.ref}'")
        return self
