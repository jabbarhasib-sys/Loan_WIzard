"""Condition evaluation with three-valued (Kleene) logic.

A comparison against a missing fact is *unknown*, not false. Unknown propagates
through all/any/not so a rule can only pass on evidence, and the engine can tell
"the applicant is too young" apart from "we never established the age".
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from loan_wizard.rules.dsl import AllOf, AnyOf, Comparison, Condition, Not, Op


class RuleEvaluationError(Exception):
    """A rule compared incompatible types: a defect in the ruleset, not the data."""


# (result, missing_fields). ``result is None`` means unknown; missing_fields is
# only populated in that case.
Tri = tuple[bool | None, tuple[str, ...]]

_ABSENT = object()


def _resolve(context: Mapping[str, Any], path: str) -> Any:
    node: Any = context
    for part in path.split("."):
        if not isinstance(node, Mapping) or part not in node:
            return _ABSENT
        node = node[part]
    return _ABSENT if node is None else node


def _kind(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int | float | Decimal):
        return "number"
    if isinstance(value, str):
        return "str"
    raise RuleEvaluationError(f"unsupported operand type {type(value).__name__}")


def _normalise(value: Any) -> Any:
    """Compare numbers as Decimals so 0.1 + 0.2 style float noise never decides a loan."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, int):
        return Decimal(value)
    return value


def _compare(cmp: Comparison, context: Mapping[str, Any], params: Mapping[str, Any]) -> Tri:
    left = _resolve(context, cmp.field)
    if left is _ABSENT:
        return None, (cmp.field,)

    right = params[cmp.ref.removeprefix("params.")] if cmp.ref else cmp.value
    members = right if cmp.op in {Op.IN, Op.NOT_IN} else [right]
    left_kind = _kind(left)
    if any(_kind(m) != left_kind for m in members):
        raise RuleEvaluationError(
            f"type mismatch comparing {cmp.field} ({left_kind}) with {right!r}"
        )
    if cmp.op in {Op.GT, Op.GTE, Op.LT, Op.LTE} and left_kind != "number":
        raise RuleEvaluationError(f"'{cmp.op}' requires numeric operands on {cmp.field}")

    lhs = _normalise(left)
    rhs = [_normalise(m) for m in right] if isinstance(right, list) else _normalise(right)

    match cmp.op:
        case Op.EQ:
            return lhs == rhs, ()
        case Op.NE:
            return lhs != rhs, ()
        case Op.GT:
            return lhs > rhs, ()
        case Op.GTE:
            return lhs >= rhs, ()
        case Op.LT:
            return lhs < rhs, ()
        case Op.LTE:
            return lhs <= rhs, ()
        case Op.IN:
            return lhs in rhs, ()
        case Op.NOT_IN:
            return lhs not in rhs, ()
    raise RuleEvaluationError(f"unhandled operator {cmp.op}")  # pragma: no cover


def _merge_missing(results: list[Tri]) -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for result, missing in results:
        if result is None:
            seen.update(dict.fromkeys(missing))
    return tuple(seen)


def evaluate_condition(
    condition: Condition, context: Mapping[str, Any], params: Mapping[str, Any]
) -> Tri:
    match condition:
        case Comparison():
            return _compare(condition, context, params)
        case AllOf():
            results = [evaluate_condition(c, context, params) for c in condition.all_of]
            if any(r is False for r, _ in results):
                return False, ()
            missing = _merge_missing(results)
            return (None, missing) if missing else (True, ())
        case AnyOf():
            results = [evaluate_condition(c, context, params) for c in condition.any_of]
            if any(r is True for r, _ in results):
                return True, ()
            missing = _merge_missing(results)
            return (None, missing) if missing else (False, ())
        case Not():
            result, missing = evaluate_condition(condition.negated, context, params)
            return (None, missing) if result is None else (not result, ())
    raise RuleEvaluationError(
        f"unknown condition node {type(condition).__name__}"
    )  # pragma: no cover
