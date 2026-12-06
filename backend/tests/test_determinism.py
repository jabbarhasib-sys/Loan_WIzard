from __future__ import annotations

from loan_wizard.hashing import canonical_json, sha256_hex
from loan_wizard.rules import RulesEngine
from tests.conftest import POLICY_PATH


def test_same_input_same_result_repeatedly(engine, clean_facts, clean_offer):
    first_elig = engine.evaluate_eligibility(clean_facts)
    first_aff = engine.evaluate_affordability(clean_facts, clean_offer)
    for _ in range(50):
        assert engine.evaluate_eligibility(clean_facts) == first_elig
        assert engine.evaluate_affordability(clean_facts, clean_offer) == first_aff


def test_independent_engines_agree_on_version_and_results(engine, clean_facts):
    other = RulesEngine.from_yaml(POLICY_PATH)
    assert other.rules_version == engine.rules_version
    assert sha256_hex(other.evaluate_eligibility(clean_facts)) == sha256_hex(
        engine.evaluate_eligibility(clean_facts)
    )


def test_results_follow_ruleset_order(engine, clean_facts):
    ids = [o.rule_id for o in engine.evaluate_eligibility(clean_facts).outcomes]
    assert ids == sorted(ids)
    assert ids == [rid for rid in engine.rule_ids if rid.startswith("ELG-")]


def test_canonical_json_ignores_key_order():
    assert canonical_json({"b": 1, "a": 2}) == canonical_json({"a": 2, "b": 1})


def test_decimal_scale_does_not_change_hash():
    from decimal import Decimal

    assert sha256_hex({"v": Decimal("100.00")}) == sha256_hex({"v": Decimal("100")})
