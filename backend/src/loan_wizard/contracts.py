"""Single source of truth for which models are shared with the frontend.

``scripts/export_schemas.py`` writes these to ``shared/schemas`` and a test fails
when the committed files drift from the Pydantic models.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from loan_wizard import schemas
from loan_wizard.schemas import admin, identity, onboarding, verification


@dataclass(frozen=True)
class Contract:
    model: type[BaseModel]
    # Requests are validated (what a client may send); responses are serialised
    # (what a client receives, e.g. Decimal becomes a string).
    mode: Literal["validation", "serialization"] = "validation"


CONTRACTS: tuple[Contract, ...] = (
    Contract(schemas.GraphState),
    Contract(schemas.AuditRecord),
    Contract(schemas.ExtractedApplication),
    Contract(schemas.VerifiedFacts),
    Contract(schemas.ConsentResult),
    Contract(schemas.RiskResult),
    Contract(schemas.OfferTerms),
    Contract(schemas.PricingResult),
    Contract(schemas.StageResult),
    Contract(schemas.ManualReviewCase),
    Contract(schemas.ExplanationResult),
    Contract(onboarding.ApplicationFieldsUpdate),
    Contract(onboarding.SubmitRequest),
    Contract(onboarding.ApplicationView, "serialization"),
    Contract(onboarding.SubmitResponse, "serialization"),
    Contract(onboarding.ApiError, "serialization"),
    Contract(identity.IdentitySubmission),
    Contract(admin.DecisionRequest),
    Contract(admin.CaseList, "serialization"),
    Contract(admin.CaseDetail, "serialization"),
    Contract(verification.ConsentSubmission),
    Contract(verification.LivenessSubmission),
    Contract(verification.ConsentScript, "serialization"),
    Contract(verification.ConsentOutcome, "serialization"),
    Contract(verification.VideoSessionView, "serialization"),
    Contract(verification.LivenessChallengeView, "serialization"),
    Contract(verification.LivenessOutcome, "serialization"),
)


def render(contract: Contract) -> str:
    schema = contract.model.model_json_schema(mode=contract.mode)
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def write_all(out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    for contract in CONTRACTS:
        (out_dir / f"{contract.model.__name__}.json").write_text(render(contract), "utf-8")
    return len(CONTRACTS)


def stale_files(out_dir: Path) -> list[str]:
    """Names of schema files that are missing or differ from the models."""
    stale = []
    for contract in CONTRACTS:
        target = out_dir / f"{contract.model.__name__}.json"
        if not target.exists() or target.read_text("utf-8") != render(contract):
            stale.append(target.name)
    return stale
