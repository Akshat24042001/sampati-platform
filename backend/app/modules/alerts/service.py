"""Alerts to Telegram and WhatsApp (D39, D63): queue a job per channel for each new or cleared incident,
send due jobs, retry with backoff. Each channel has its own jobs, so one failing never holds up another.

Every job is audited when it is queued and when it ends (sent, held, summarized, or given up). A retry
is not audited. Limits (D45): above `alert.telegram_max_per_hour` sent in the last hour a new alert is
held (high priority still goes when `alert.telegram_high_always`), and one summary names the held ones.
A repeat on an incident (`incidents.repeats`) is never a new job.
"""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core import registry
from backend.app.core.config import get_settings
from backend.app.core.errors import NotFoundError
from backend.app.modules.ai_look import service as ai_look
from backend.app.modules.alerts import channels, connection, late, messages, repository
from backend.app.modules.alerts import config as alert_config
from backend.app.modules.alerts.channels import Channel
from backend.app.modules.alerts.config import APPS, POLL_KEY, Config
from backend.app.modules.alerts.models import AlertJob
from backend.app.modules.cameras import service as cameras
from backend.app.modules.features import accounts
from backend.app.modules.incidents import service as incidents
from backend.app.modules.incidents.models import Incident
from backend.app.modules.logs import service as audit
from backend.app.modules.ppe import service as ppe
from backend.app.modules.rules import service as rules
from backend.app.modules.settings import service as settings_service
from backend.app.modules.zones import service as zones

logger = logging.getLogger(__name__)

ACTOR = "system:alerts"
ENTITY = "alert_job"
BACKOFF_CAP_SECONDS = 600
DEFAULT_TIMEZONE = "Asia/Kolkata"
INCIDENTS_PATH = "/incidents/"
CAP_PERIOD = timedelta(hours=1)  # `alert.telegram_max_per_hour` counts sent alerts in this period
HIGH = "high"


async def _queue(
    session: AsyncSession,
    channel: Channel,
    site_id: uuid.UUID,
    incident: Incident,
    kind: str,
    next_try_at: datetime,
) -> None:
    job_id = await repository.add_job(session, channel.key, incident.id, kind, next_try_at)
    if job_id is None:
        return
    await audit.record(
        session,
        action="alert_job.create",
        entity_type=ENTITY,
        entity_id=str(job_id),
        actor_label=ACTOR,
        site_id=site_id,
        new_value={"incident_id": str(incident.id), "channel": channel.app, "kind": kind},
    )


async def _photo(session: AsyncSession, incident_id: uuid.UUID) -> Path | None:
    try:
        return await incidents.snapshot_file(session, incident_id)
    except NotFoundError:
        return None


async def create_jobs(
    session: AsyncSession, channel: Channel, site_id: uuid.UUID, config: Config, now: datetime
) -> None:
    """Only incidents newer than the max age, and than the switch, so nothing old is replayed."""
    since = await alert_config.since(session, site_id, channel.app, config, now)
    for incident in await repository.new_incidents(session, channel.key, site_id, since):
        ready = now if await _photo(session, incident.id) else incident.opened_at + config.photo_wait
        await _queue(session, channel, site_id, incident, "opened", ready)
    if not config.send_cleared:
        return
    for incident in await repository.newly_resolved(session, channel.key, site_id, since):
        await _queue(session, channel, site_id, incident, "closed", now)


async def _language(session: AsyncSession) -> str:
    return str(await settings_service.site_value(session, "look.language"))


async def _facts(session: AsyncSession, incident: Incident) -> messages.Facts:
    rule = await rules.name_and_items(session, incident.rule_key)
    name = await zones.name_of(session, incident.subject_id) or await cameras.name_of(
        session, incident.subject_id
    )
    items = await ppe.names_of(session, [uuid.UUID(i) for i in rule[1]]) if rule and rule[1] else []
    return messages.Facts(
        severity=incident.severity,
        rule_name=rule[0] if rule else incident.measure,
        subject=name or messages.words(await _language(session))["a_zone"],
        measure=incident.measure,
        compare=incident.compare,
        threshold=incident.threshold,
        value=incident.value,
        opened_at=incident.opened_at,
        resolved_at=incident.resolved_at,
        items=tuple(items),
        found_late=incident.found_late,
        blocked_percent=int(incident.explanation.get("covered_percent") or 0),
    )


def _link(incident_id: uuid.UUID | None = None) -> str:
    """The Alerts screen, opened on one alert when an id is given."""
    base = get_settings().public_url.rstrip("/") + INCIDENTS_PATH
    return base if incident_id is None else f"{base}?id={incident_id}"


async def _finish(
    session: AsyncSession, site_id: uuid.UUID, job: AlertJob, status: str, error: str | None, now: datetime
) -> None:
    job.status, job.last_error = status, error
    job.sent_at = now if status == "sent" else None
    await audit.record(
        session,
        action=f"alert_job.{status}",
        entity_type=ENTITY,
        entity_id=str(job.id),
        actor_label=ACTOR,
        site_id=site_id,
        new_value={"kind": job.kind, "attempts": job.attempts, "error": error},
    )


def _retry(job: AlertJob, error: str | None, config: Config, now: datetime) -> None:
    wait = min(config.retry_wait * 2 ** (job.attempts - 1), max(BACKOFF_CAP_SECONDS, config.retry_wait))
    job.last_error = error
    job.next_try_at = now + timedelta(seconds=wait)


async def _send_job(
    session: AsyncSession,
    site_id: uuid.UUID,
    job: AlertJob,
    channel: Channel,
    config: Config,
    now: datetime,
) -> bool:
    """Send one job. False means the app could not be reached, so the round should stop."""
    incident = await repository.incident(session, job.incident_id)
    if incident is None or now - job.created_at > config.max_age:
        await _finish(session, site_id, job, "failed", "gave up", now)
        return True
    if job.kind == "opened" and await _over_cap(session, channel, incident, config, now):
        await _finish(session, site_id, job, "held", None, now)
        return True
    facts = await _facts(session, incident)
    lang = await _language(session)
    if job.kind == "opened":
        timezone = await repository.site_timezone(session, site_id) or DEFAULT_TIMEZONE
        photo = await _photo(session, incident.id)
        if facts.blocked_percent:
            thing = await ai_look.what_blocks(session, site_id, incident.id, photo, now)
            facts = replace(facts, blocked_by=thing)
        text = messages.opened_text(facts, timezone, _link(incident.id), lang)
    else:
        text, photo = messages.closed_text(facts, lang), None
    job.attempts += 1
    result = await channel.client.send(text, photo)
    if result.ok:
        await _finish(session, site_id, job, "sent", None, now)
    else:
        _retry(job, result.error, config, now)
        logger.warning("%s send failed (attempt %s): %s", channel.app, job.attempts, result.error)
    return not result.network


async def _over_cap(
    session: AsyncSession, channel: Channel, incident: Incident, config: Config, now: datetime
) -> bool:
    if config.max_per_hour is None or (config.high_always and incident.severity == HIGH):
        return False
    return await repository.sent_since(session, channel.key, now - CAP_PERIOD) >= config.max_per_hour


async def send_summary(
    session: AsyncSession, site_id: uuid.UUID, config: Config, channel: Channel, now: datetime
) -> None:
    """One message for the held alerts, once the oldest has waited `alert.telegram_summary_minutes`."""
    held = await repository.held_jobs(session, channel.key)
    if not held or now - held[0].created_at < config.summary_every:
        return
    counts: Counter[str] = Counter()
    for job in held:
        incident = await repository.incident(session, job.incident_id)
        if incident is not None:
            counts[messages.headline(await _facts(session, incident), await _language(session))] += 1
    minutes = int(config.summary_every.total_seconds()) // messages.SECONDS_PER_MINUTE
    result = await channel.client.send(
        messages.summary_text(counts.most_common(), minutes, _link(), await _language(session)), None
    )
    if not result.ok:
        logger.warning("%s summary not sent: %s", channel.app, result.error)
        return
    for job in held:
        await _finish(session, site_id, job, "summarized", None, now)
    await session.commit()


async def send_due(
    session: AsyncSession, site_id: uuid.UUID, config: Config, channel: Channel, now: datetime
) -> None:
    for job in await repository.due_jobs(session, channel.key, now):
        reachable = await _send_job(session, site_id, job, channel, config, now)
        await session.commit()
        if not reachable:
            return


async def _late_high(
    session: AsyncSession, site_id: uuid.UUID, config: Config, channel: Channel, now: datetime
) -> None:
    """High priority alerts found late go by themselves, as soon as they are found (D17, D53)."""
    for incident in await late.next_high(session, channel.key, site_id, now, config.max_per_hour):
        await _queue(session, channel, site_id, incident, "opened", now)
    await session.commit()


async def _late_summary(
    session: AsyncSession, site_id: uuid.UUID, opened: list[Channel], now: datetime
) -> None:
    """Once every catch-up job is over, one summary of everything. It counts as told when at least one
    channel took it, so a channel that keeps failing cannot make the others get it again and again."""
    jobs = await late.finished(session, site_id, now)
    if not jobs:
        return
    found = await late.incidents_of(session, site_id, jobs)
    if found or late.worth_telling(jobs):
        timezone = await repository.site_timezone(session, site_id) or DEFAULT_TIMEZONE
        facts = [await _facts(session, i) for i in found]
        lang = await _language(session)
        text = messages.away_text(facts, late.away(jobs), timezone, _link(), lang)
        results = [await channel.client.send(text, None) for channel in opened]
        for channel, result in zip(opened, results, strict=True):
            if not result.ok:
                logger.warning("%s late summary not sent: %s", channel.app, result.error)
        if not any(result.ok for result in results):
            return
    await late.mark_told(session, site_id, jobs, now)
    await session.commit()


async def run_cycle(
    factory: async_sessionmaker[AsyncSession],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    now: datetime | None = None,
) -> int:
    """One worker round. Returns the seconds to wait before the next one."""
    now = now or datetime.now(UTC)
    async with factory() as session:
        try:
            site_id = await settings_service.require_site(session)
        except NotFoundError:
            return int(registry.default_of(POLL_KEY) or 0)
        config = await alert_config.load(session, site_id)
        settings = await accounts.settings_now(session)
        opened = [
            channel
            for app in APPS
            if app in config.enabled
            for channel in channels.open_app(app, settings, config.timeout, transport)
        ]
        for channel in opened:
            await create_jobs(session, channel, site_id, config, now)
            await session.commit()
            await send_due(session, site_id, config, channel, now)
            await send_summary(session, site_id, config, channel, now)
            await _late_high(session, site_id, config, channel, now)
        if opened:
            await _late_summary(session, site_id, opened, now)
            timezone = await repository.site_timezone(session, site_id) or DEFAULT_TIMEZONE
            await connection.tell(session, site_id, opened, now, timezone, await _language(session))
    return config.poll
