from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from loan_wizard.rules.dsl import RuleSet


class RuleSetError(Exception):
    """The ruleset file is unreadable or violates the rule schema."""


def load_ruleset(path: Path) -> RuleSet:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise RuleSetError(f"cannot read ruleset {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise RuleSetError(f"ruleset {path} must be a mapping at the top level")
    try:
        return RuleSet.model_validate(raw)
    except ValidationError as exc:
        raise RuleSetError(f"invalid ruleset {path}:\n{exc}") from exc
