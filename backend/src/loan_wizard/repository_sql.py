"""SQLAlchemy implementation of the ApplicationRepository protocol.

Persists ``GraphState`` in Postgres while keeping the synchronous repository protocol
used by the service layer. All async engine operations run on a single dedicated
background event-loop thread so ``asyncpg`` pooled connections never cross loops.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from threading import Thread
from typing import Any, TypeVar

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from loan_wizard.config import Settings
from loan_wizard.db import ApplicationModel, AuditRecordModel, Base, TimelineEventModel
from loan_wizard.onboarding.errors import ApplicationNotFoundError
from loan_wizard.onboarding.repository import ApplicationRepository
from loan_wizard.schemas import GraphState

T = TypeVar("T")

__all__ = [
    "ApplicationModel",
    "AuditRecordModel",
    "Base",
    "SqlAlchemyApplicationRepository",
    "TimelineEventModel",
]


class _LoopRunner:
    """Runs coroutines on a persistent background event loop thread."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = Thread(target=self._run_forever, daemon=True, name="sql-repo-loop")
        self._thread.start()

    def _run_forever(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def run(self, coro: Coroutine[Any, Any, T]) -> T:
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result()

    def stop(self) -> None:
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)
        self._loop.close()


class SqlAlchemyApplicationRepository(ApplicationRepository):
    """Persist ``GraphState`` in Postgres using SQLAlchemy."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        db_url = self._settings.database_url
        if db_url.startswith("postgresql://"):
            db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        self._runner = _LoopRunner()

        async def _init_engine() -> tuple[Any, async_sessionmaker[AsyncSession]]:
            engine = create_async_engine(db_url, echo=False, future=True, pool_pre_ping=True)
            sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return engine, sessionmaker

        try:
            self._engine, self._sessionmaker = self._runner.run(_init_engine())
        except Exception:
            self._runner.stop()
            raise

    def close(self) -> None:
        async def _dispose() -> None:
            await self._engine.dispose()

        try:
            self._runner.run(_dispose())
        finally:
            self._runner.stop()

    def ping(self) -> bool:
        async def _ping() -> bool:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True

        return self._runner.run(_ping())

    @staticmethod
    def _load_state(data: dict[str, Any]) -> GraphState:
        return GraphState.model_validate(data)

    @staticmethod
    def _dump_state(state: GraphState) -> dict[str, Any]:
        return state.model_dump(mode="json")

    @staticmethod
    def _record_append_only(
        session: AsyncSession,
        previous: GraphState | None,
        updated: GraphState,
    ) -> None:
        prev_timeline_len = len(previous.timeline) if previous else 0
        for event in updated.timeline[prev_timeline_len:]:
            session.add(
                TimelineEventModel(
                    application_id=updated.application_id,
                    at=event.at,
                    component=event.component,
                    event=event.event,
                    reason_codes=list(event.reason_codes),
                )
            )
        prev_audit_len = len(previous.audit_log) if previous else 0
        for audit in updated.audit_log[prev_audit_len:]:
            session.add(
                AuditRecordModel(
                    application_id=updated.application_id,
                    created_at=audit.created_at,
                    data=audit.model_dump(mode="json"),
                )
            )

    def create_if_absent(
        self, idempotency_key: str, build: Callable[[], GraphState]
    ) -> tuple[GraphState, bool]:
        async def _inner() -> tuple[GraphState, bool]:
            async with self._sessionmaker() as session:
                stmt = select(ApplicationModel).where(
                    ApplicationModel.idempotency_key == idempotency_key
                )
                existing = (await session.execute(stmt)).scalar_one_or_none()
                if existing is not None:
                    return self._load_state(existing.state_json).model_copy(deep=True), False

                state = build()
                appl = ApplicationModel(
                    application_id=state.application_id,
                    idempotency_key=idempotency_key,
                    version=1,
                    state_json=self._dump_state(state),
                )
                try:
                    async with session.begin():
                        session.add(appl)
                        self._record_append_only(session, None, state)
                    return state.model_copy(deep=True), True
                except IntegrityError:
                    await session.rollback()
                    existing = (await session.execute(stmt)).scalar_one()
                    return self._load_state(existing.state_json).model_copy(deep=True), False

        return self._runner.run(_inner())

    def get(self, application_id: str) -> GraphState:
        async def _inner() -> GraphState:
            async with self._sessionmaker() as session:
                stmt = select(ApplicationModel).where(
                    ApplicationModel.application_id == application_id
                )
                appl = (await session.execute(stmt)).scalar_one_or_none()
                if appl is None:
                    raise NoResultFound
                return self._load_state(appl.state_json).model_copy(deep=True)

        try:
            return self._runner.run(_inner())
        except NoResultFound as exc:
            raise ApplicationNotFoundError from exc

    def mutate(self, application_id: str, change: Callable[[GraphState], GraphState]) -> GraphState:
        async def _inner() -> GraphState:
            async with self._sessionmaker() as session:
                async with session.begin():
                    stmt = (
                        select(ApplicationModel)
                        .where(ApplicationModel.application_id == application_id)
                        .with_for_update()
                    )
                    appl = (await session.execute(stmt)).scalar_one_or_none()
                    if appl is None:
                        raise NoResultFound
                    current_state = self._load_state(appl.state_json)
                    updated_state = change(current_state.model_copy(deep=True))
                    appl.version = appl.version + 1
                    appl.state_json = self._dump_state(updated_state)
                    self._record_append_only(session, current_state, updated_state)
                return updated_state.model_copy(deep=True)

        try:
            return self._runner.run(_inner())
        except NoResultFound as exc:
            raise ApplicationNotFoundError from exc

    def list_all(self) -> list[GraphState]:
        async def _inner() -> list[GraphState]:
            async with self._sessionmaker() as session:
                stmt = select(ApplicationModel).order_by(ApplicationModel.created_at.asc())
                apps = (await session.execute(stmt)).scalars().all()
                states = [self._load_state(a.state_json) for a in apps]
                return sorted(
                    states,
                    key=lambda s: s.timeline[0].at if s.timeline else s.application_id,  # type: ignore[arg-type,return-value]
                )

        return self._runner.run(_inner())
