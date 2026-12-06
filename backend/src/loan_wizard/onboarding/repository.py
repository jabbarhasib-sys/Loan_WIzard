"""Application storage.

Slice 2 keeps applications in memory behind a small protocol so the service does
not care where they live. A Postgres implementation replaces this later without
touching the service or API.
"""

from __future__ import annotations

from collections.abc import Callable
from threading import Lock
from typing import Protocol

from loan_wizard.onboarding.errors import ApplicationNotFoundError
from loan_wizard.schemas import GraphState


class ApplicationRepository(Protocol):
    def create_if_absent(
        self, idempotency_key: str, build: Callable[[], GraphState]
    ) -> tuple[GraphState, bool]:
        """Return ``(state, created)``. A repeated key returns the original application."""

    def get(self, application_id: str) -> GraphState:
        """Raise ``ApplicationNotFoundError`` when unknown."""

    def mutate(self, application_id: str, change: Callable[[GraphState], GraphState]) -> GraphState:
        """Apply ``change`` atomically. If it raises, nothing is stored."""


class InMemoryApplicationRepository:
    """Thread-safe, process-local. Contents are lost on restart (demo only)."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._by_id: dict[str, GraphState] = {}
        self._id_by_key: dict[str, str] = {}

    def create_if_absent(
        self, idempotency_key: str, build: Callable[[], GraphState]
    ) -> tuple[GraphState, bool]:
        with self._lock:
            existing_id = self._id_by_key.get(idempotency_key)
            if existing_id is not None:
                return self._by_id[existing_id].model_copy(deep=True), False
            state = build()
            self._by_id[state.application_id] = state.model_copy(deep=True)
            self._id_by_key[idempotency_key] = state.application_id
            return state, True

    def get(self, application_id: str) -> GraphState:
        with self._lock:
            state = self._by_id.get(application_id)
            if state is None:
                raise ApplicationNotFoundError
            return state.model_copy(deep=True)

    def mutate(self, application_id: str, change: Callable[[GraphState], GraphState]) -> GraphState:
        with self._lock:
            current = self._by_id.get(application_id)
            if current is None:
                raise ApplicationNotFoundError
            updated = change(current.model_copy(deep=True))
            self._by_id[application_id] = updated.model_copy(deep=True)
            return updated

    def list_all(self) -> list[GraphState]:
        with self._lock:
            states = [state.model_copy(deep=True) for state in self._by_id.values()]
        return sorted(states, key=lambda state: state.timeline[0].at)
