"""Non-blocking async batched request logger backed by asyncio.Queue."""

import asyncio
import contextlib
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pylosai.db.models import RequestLog
from pylosai.db.session import set_tenant_context


@dataclass(frozen=True, slots=True)
class LogEvent:
    """In-memory log event queued without blocking the HTTP response."""

    org_id: uuid.UUID
    request_id: str
    model: str
    provider_name: str
    status_code: int
    latency_ms: float
    cache_status: str
    request_payload: dict[str, Any]
    error_message: str | None = None


class AsyncBatchLogger:
    """Buffers request logs in a bounded asyncio.Queue and flushes in batches."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        max_queue_size: int = 10_000,
        batch_size: int = 50,
        flush_interval_seconds: float = 1.0,
    ) -> None:
        self._session_factory = session_factory
        self._queue: asyncio.Queue[LogEvent] = asyncio.Queue(maxsize=max_queue_size)
        self._batch_size = batch_size
        self._flush_interval = flush_interval_seconds
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def enqueue(self, event: LogEvent) -> bool:
        """Non-blocking enqueue; drops gracefully if queue is full so responses never stall."""
        try:
            self._queue.put_nowait(event)
            return True
        except asyncio.QueueFull:
            return False

    def start(self) -> None:
        """Start the background batch-flusher task."""
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """Signal the worker to stop and flush any remaining queued events."""
        self._stop_event.set()
        if self._task is not None:
            await self._task
        await self.flush_once()

    async def _run(self) -> None:
        while not self._stop_event.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop_event.wait(), timeout=self._flush_interval)
            await self.flush_once()

    async def flush_once(self) -> int:
        """Drain up to batch_size events and persist them grouped by org_id for RLS."""
        batch: list[LogEvent] = []
        while len(batch) < self._batch_size:
            try:
                batch.append(self._queue.get_nowait())
            except asyncio.QueueEmpty:
                break

        if not batch:
            return 0

        by_org: dict[uuid.UUID, list[LogEvent]] = {}
        for item in batch:
            by_org.setdefault(item.org_id, []).append(item)

        async with self._session_factory() as session:
            for org_id, items in by_org.items():
                await set_tenant_context(session, org_id)
                for ev in items:
                    session.add(
                        RequestLog(
                            org_id=ev.org_id,
                            request_id=ev.request_id,
                            model=ev.model,
                            provider_name=ev.provider_name,
                            status_code=ev.status_code,
                            latency_ms=ev.latency_ms,
                            cache_status=ev.cache_status,
                            request_payload=ev.request_payload,
                            error_message=ev.error_message,
                        )
                    )
            await session.commit()
        return len(batch)
