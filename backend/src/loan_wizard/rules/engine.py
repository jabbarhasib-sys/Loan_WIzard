from __future__ import annotations

from pathlib import Path
from typing import Any

from loan_wizard.hashing import sha256_hex
from loan_wizard.rules.affordability import compute_affordability
from loan_wizard.rules.dsl import Rule, RuleSet
from loan_wizard.rules.evaluator import evaluate_condition
from loan_wizard.rules.loader import load_ruleset
from loan_wizard.schemas.facts import VerifiedFacts
from loan_wizard.schemas.outputs import OfferTerms
from loan_wizard.schemas.rule_results import (
    DATA_MISSING_CODE,
    RuleOutcome,
    RuleStatus,
    Stage,
    StageResult,
)


class RulesEngine:
    """Two-pass, data-driven policy engine.

    Pass 1 (eligibility) sees verified facts only. Pass 2 (affordability) runs once
    a priced offer exists. The engine is pure: the same ruleset and inputs always
    produce an identical ``StageResult``, in ruleset order, with no clock or I/O.
    """

    def __init__(self, ruleset: RuleSet) -> None:
        self._params: dict[str, Any] = dict(ruleset.parameters)
        self._rules: dict[Stage, tuple[Rule, ...]] = {
            stage: tuple(r for r in ruleset.rules if r.stage is stage) for stage in Stage
        }
        self.rules_version = f"{ruleset.version}+{sha256_hex(ruleset)[:12]}"
        self.descriptions: dict[str, str] = {r.id: r.description for r in ruleset.rules}

    @classmethod
    def from_yaml(cls, path: Path) -> RulesEngine:
        return cls(load_ruleset(path))

    @property
    def rule_ids(self) -> tuple[str, ...]:
        return tuple(r.id for rules in self._rules.values() for r in rules)

    def evaluate_eligibility(self, facts: VerifiedFacts) -> StageResult:
        return self._run(Stage.ELIGIBILITY, {"facts": facts.model_dump()})

    def evaluate_affordability(self, facts: VerifiedFacts, offer: OfferTerms) -> StageResult:
        context = {
            "facts": facts.model_dump(),
            "offer": offer.model_dump(),
            "affordability": compute_affordability(facts, offer).model_dump(),
        }
        return self._run(Stage.AFFORDABILITY, context)

    def _run(self, stage: Stage, context: dict[str, Any]) -> StageResult:
        outcomes = tuple(self._evaluate_rule(rule, context) for rule in self._rules[stage])
        return StageResult(stage=stage, rules_version=self.rules_version, outcomes=outcomes)

    def _evaluate_rule(self, rule: Rule, context: dict[str, Any]) -> RuleOutcome:
        result, missing = evaluate_condition(rule.condition, context, self._params)
        if result is True:
            return RuleOutcome(rule_id=rule.id, status=RuleStatus.PASSED)
        if result is None:
            return RuleOutcome(
                rule_id=rule.id,
                status=RuleStatus.MISSING_DATA,
                severity=rule.on_missing_severity,
                reason_code=DATA_MISSING_CODE,
                missing_fields=missing,
            )
        return RuleOutcome(
            rule_id=rule.id,
            status=RuleStatus.FAILED,
            severity=rule.severity,
            reason_code=rule.reason_code,
        )
