from __future__ import annotations

import copy
import re
from typing import Any, ClassVar

import pytest
from pydantic import ValidationError

from loan_wizard.rules import RulesEngine, RuleSetError, load_ruleset
from loan_wizard.rules.dsl import RuleSet
from loan_wizard.rules.evaluator import RuleEvaluationError
from loan_wizard.schemas import Outcome, VerifiedFacts


def make_ruleset(rules: list[dict[str, Any]], **parameters: Any) -> RuleSet:
    return RuleSet.model_validate(
        {"version": "0.0.1", "parameters": parameters or {"x": 1}, "rules": rules}
    )


def rule(rule_id: str = "ELG-001", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": rule_id,
        "stage": "eligibility",
        "description": "test rule",
        "condition": {"field": "facts.age", "op": "gte", "value": 21},
        "severity": "hard",
        "reason_code": "AGE_BELOW_MIN",
    }
    return base | overrides


def test_eligibility_rules_cannot_reference_the_offer():
    bad = rule(condition={"field": "offer.emi", "op": "lte", "value": 1})
    with pytest.raises(ValidationError, match=r"cannot reference 'offer"):
        make_ruleset([bad])


def test_eligibility_rules_cannot_reference_affordability():
    bad = rule(condition={"field": "affordability.foir", "op": "lte", "value": 1})
    with pytest.raises(ValidationError, match=r"cannot reference 'affordability"):
        make_ruleset([bad])


def test_unknown_field_is_rejected_at_load_time():
    bad = rule(condition={"field": "facts.agee", "op": "gte", "value": 21})
    with pytest.raises(ValidationError, match=re.escape("unknown field 'facts.agee'")):
        make_ruleset([bad])


def test_unknown_parameter_is_rejected():
    bad = rule(condition={"field": "facts.age", "op": "gte", "ref": "params.nope"})
    with pytest.raises(ValidationError, match="unknown parameter"):
        make_ruleset([bad])


def test_duplicate_ids_are_rejected():
    with pytest.raises(ValidationError, match="duplicate rule ids"):
        make_ruleset([rule("ELG-001"), rule("ELG-001")])


def test_id_prefix_must_match_stage():
    with pytest.raises(ValidationError, match="ELG- prefix"):
        make_ruleset([rule("AFF-001")])


def test_operand_must_be_exactly_one_of_value_or_ref():
    both = rule(condition={"field": "facts.age", "op": "gte", "value": 1, "ref": "params.x"})
    neither = rule(condition={"field": "facts.age", "op": "gte"})
    for bad in (both, neither):
        with pytest.raises(ValidationError, match="exactly one of"):
            make_ruleset([bad])


def test_extra_keys_are_rejected():
    with pytest.raises(ValidationError):
        make_ruleset([rule(surprise=True)])


def test_type_mismatch_is_a_ruleset_defect_not_a_pass():
    engine = RulesEngine(
        make_ruleset([rule(condition={"field": "facts.age", "op": "eq", "value": "thirty"})])
    )
    with pytest.raises(RuleEvaluationError, match="type mismatch"):
        engine.evaluate_eligibility(VerifiedFacts(age=30))


def test_bool_is_not_a_number():
    engine = RulesEngine(
        make_ruleset([rule(condition={"field": "facts.spoof_detected", "op": "eq", "value": 0})])
    )
    with pytest.raises(RuleEvaluationError):
        engine.evaluate_eligibility(VerifiedFacts(spoof_detected=False))


def test_ordering_ops_reject_non_numbers():
    engine = RulesEngine(
        make_ruleset([rule(condition={"field": "facts.region", "op": "gt", "value": "AA"})])
    )
    with pytest.raises(RuleEvaluationError, match="requires numeric"):
        engine.evaluate_eligibility(VerifiedFacts(region="KA"))


def test_malformed_yaml_raises_ruleset_error(tmp_path):
    path = tmp_path / "broken.yaml"
    path.write_text("rules: [unclosed", encoding="utf-8")
    with pytest.raises(RuleSetError):
        load_ruleset(path)


def test_non_mapping_yaml_raises_ruleset_error(tmp_path):
    path = tmp_path / "list.yaml"
    path.write_text("- a\n- b\n", encoding="utf-8")
    with pytest.raises(RuleSetError, match="mapping"):
        load_ruleset(path)


def test_missing_file_raises_ruleset_error(tmp_path):
    with pytest.raises(RuleSetError, match="cannot read"):
        load_ruleset(tmp_path / "absent.yaml")


class TestThreeValuedLogic:
    """Unknown must propagate through all/any/not without ever passing silently."""

    @staticmethod
    def outcome(condition: dict[str, Any], facts: VerifiedFacts) -> Outcome:
        engine = RulesEngine(make_ruleset([rule(condition=condition)]))
        return engine.evaluate_eligibility(facts).outcome

    age_ok: ClassVar[dict[str, Any]] = {"field": "facts.age", "op": "gte", "value": 21}
    geo_ok: ClassVar[dict[str, Any]] = {"field": "facts.geo_match", "op": "eq", "value": True}

    def test_all_with_false_and_unknown_is_false(self):
        facts = VerifiedFacts(age=18)  # geo unknown
        assert self.outcome({"all": [self.age_ok, self.geo_ok]}, facts) is Outcome.REJECT

    def test_all_with_true_and_unknown_is_unknown(self):
        facts = VerifiedFacts(age=30)
        assert self.outcome({"all": [self.age_ok, self.geo_ok]}, facts) is Outcome.RECOLLECT

    def test_any_with_true_and_unknown_is_true(self):
        facts = VerifiedFacts(age=30)
        assert self.outcome({"any": [self.age_ok, self.geo_ok]}, facts) is Outcome.PASS

    def test_any_with_false_and_unknown_is_unknown(self):
        facts = VerifiedFacts(age=18)
        assert self.outcome({"any": [self.age_ok, self.geo_ok]}, facts) is Outcome.RECOLLECT

    def test_not_of_unknown_is_unknown(self):
        assert self.outcome({"not": self.geo_ok}, VerifiedFacts()) is Outcome.RECOLLECT

    def test_not_inverts_known_values(self):
        assert self.outcome({"not": self.geo_ok}, VerifiedFacts(geo_match=False)) is Outcome.PASS

    def test_float_parameters_compare_exactly(self):
        engine = RulesEngine(
            make_ruleset(
                [rule(condition={"field": "facts.device_risk", "op": "lte", "ref": "params.cap"})],
                cap=0.3,
            )
        )
        assert engine.evaluate_eligibility(VerifiedFacts(device_risk=0.3)).outcome is Outcome.PASS


def test_bundled_policy_loads_and_covers_both_stages(engine):
    assert engine.rule_ids[0] == "ELG-001"
    assert any(rid.startswith("AFF-") for rid in engine.rule_ids)


def test_rules_version_changes_when_a_parameter_changes():
    base = {"version": "0.0.1", "parameters": {"x": 1}, "rules": [rule()]}
    changed = copy.deepcopy(base)
    changed["parameters"]["x"] = 2
    v1 = RulesEngine(RuleSet.model_validate(base)).rules_version
    v2 = RulesEngine(RuleSet.model_validate(changed)).rules_version
    assert v1.startswith("0.0.1+") and v2.startswith("0.0.1+")
    assert v1 != v2
