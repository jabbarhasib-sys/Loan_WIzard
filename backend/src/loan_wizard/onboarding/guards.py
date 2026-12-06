from __future__ import annotations

from loan_wizard.onboarding.errors import ApplicationLockedError
from loan_wizard.schemas import ApplicationStatus, GraphState

# Only these states accept changes. Everything else (in review, decided) is read-only.
EDITABLE_STATUSES = frozenset({ApplicationStatus.IN_PROGRESS, ApplicationStatus.RECOLLECTING})


def require_editable(state: GraphState) -> None:
    if state.status not in EDITABLE_STATUSES:
        raise ApplicationLockedError
