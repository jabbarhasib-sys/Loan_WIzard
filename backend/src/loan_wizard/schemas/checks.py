"""Records of the simulated verification checks, stored on the graph state."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from loan_wizard.schemas.base import ResponseModel


class ProviderResultView(ResponseModel):
    """One check's outcome, safe to show a reviewer. Strings only, never ID numbers."""

    name: str
    provider: Literal["simulated"] = "simulated"
    version: str
    summary: dict[str, str]


class VerificationRecord(BaseModel):
    """The last verification run. ``inputs_hash`` makes a repeat run a no-op."""

    model_config = ConfigDict(frozen=True)

    inputs_hash: str
    as_of: date
    providers: tuple[ProviderResultView, ...] = Field(default=())
