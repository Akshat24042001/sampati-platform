"""One Postgres LISTEN connection, fanned out to subscriber queues (D24, D26).

Database triggers (migration 0006) send `pg_notify('sampati_live', '{"kind", "id", "site_id"}')`.
The hub reconnects by itself, so a database restart does not need an API restart.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass

import asyncpg

from backend.app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

CHANNEL = "sampati_live"
RETRY_SECONDS = 2.0
QUEUE_SIZE = 200
CONNECT_TIMEOUT_SECONDS = 5.0


@dataclass(frozen=True)
class LiveEvent:
    kind: str
    entity_id: str
    site_id: str

    def sse(self) -> str:
        data = json.dumps({"kind": self.kind, "id": self.entity_id, "site_id": self.site_id})
        return f"event: {self.kind}\ndata: {data}\n\n"


def parse_event(payload: str) -> LiveEvent | None:
    """Turn a notify payload into an event. Anything malformed is dropped."""
    try:
        raw = json.loads(payload)
        return LiveEvent(str(raw["kind"]), str(raw["id"]), str(raw["site_id"]))
    except (ValueError, KeyError, TypeError):
        logger.warning("live channel: dropped a payload it could not read")
        return None


class LiveHub:
    def __init__(self, settings: Settings, database: str | None = None) -> None:
        self._settings = settings
        self._database = database or settings.db_name
        self._queues: dict[asyncio.Queue[LiveEvent], str] = {}
        self._task: asyncio.Task[None] | None = None
        self.ready = asyncio.Event()

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="live-hub")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        self.ready.clear()

    def subscribe(self, site_id: str) -> asyncio.Queue[LiveEvent]:
        queue: asyncio.Queue[LiveEvent] = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._queues[queue] = site_id
        return queue

    def unsubscribe(self, queue: asyncio.Queue[LiveEvent]) -> None:
        self._queues.pop(queue, None)

    def publish(self, event: LiveEvent) -> None:
        """Hand the event to every subscriber of its site. A full queue loses its oldest event."""
        for queue, site_id in self._queues.items():
            if site_id != event.site_id:
                continue
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(event)

    def _on_notify(self, _conn: object, _pid: int, _channel: str, payload: object) -> None:
        event = parse_event(str(payload))
        if event is not None:
            self.publish(event)

    async def _connect(self) -> asyncpg.Connection:
        s = self._settings
        return await asyncpg.connect(
            host=s.db_host,
            port=s.db_port,
            user=s.app_user,
            password=s.app_password.get_secret_value(),
            database=self._database,
            timeout=CONNECT_TIMEOUT_SECONDS,
        )

    async def _listen_until_closed(self, conn: asyncpg.Connection) -> None:
        closed = asyncio.Event()
        conn.add_termination_listener(lambda _c: closed.set())
        await conn.add_listener(CHANNEL, self._on_notify)
        self.ready.set()
        logger.info("live channel listening")
        await closed.wait()
        logger.warning("live channel lost its connection, retrying")

    async def _run(self) -> None:
        while True:
            try:
                conn = await self._connect()
            except (OSError, asyncpg.PostgresError, TimeoutError) as exc:
                logger.warning("live channel cannot reach the database (%s), retrying", type(exc).__name__)
                await asyncio.sleep(RETRY_SECONDS)
                continue
            try:
                await self._listen_until_closed(conn)
            finally:
                self.ready.clear()
                await asyncio.shield(conn.close())
            await asyncio.sleep(RETRY_SECONDS)


def make_hub(database: str | None = None) -> LiveHub:
    return LiveHub(get_settings(), database)
