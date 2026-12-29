"""Read the published setup (read-only) and turn it into contracts objects (D26, blueprint 4.4).

The tables are reflected at start, so `vision` never imports `backend` and keeps running when the
API is down. Settings use the same rule as the backend (zone, then camera, then site, then default).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

from sqlalchemy import MetaData, Table, func, or_, select
from sqlalchemy.ext.asyncio import AsyncEngine

from contracts import features as signed
from contracts.rules import RuleDef
from contracts.vision import Point, ZoneDef, read_kind
from vision.catchup.plan import CatchupConfig
from vision.detect.person_filter import PersonLimits
from vision.health.blocked import SHARES, BlockedConfig
from vision.health.checker import HealthConfig
from vision.measures.still_watch import StillConfig
from vision.rules.defaults import fill_limits
from vision.strip import DEFAULT_STRIP_FRAMES, DEFAULT_STRIP_WIDTH, StripConfig
from vision.track.bytetrack import TrackConfig
from vision.zones.limits import apply_rule_limits

log = logging.getLogger(__name__)

SWITCHED = frozenset({"ppe", "blocked", "ai_look"})  # features the camera program itself runs (D68)
LISTS_TRIED = 20
PPE_MEASURE = "people_missing_ppe"

# Product defaults, copied from docs/SETTINGS.md (the backend registry holds the same numbers).
DEFAULT_CHECKS_PER_SECOND = 2.0  # camera.checks_per_second
DEFAULT_SMOOTHING_SECONDS = 3.0  # count.smoothing_seconds
DEFAULT_HOLD_SECONDS = 4.0  # count.state_hold_seconds
DEFAULT_MODEL = "nano"  # detect.model
DEFAULT_HEAD_BLUR = True  # privacy.head_blur
DEFAULT_FEET_KEPT = 200  # zone.feet_dots_kept
KEY_FEET = "zone.feet_dots_kept"
KEY_QUALITY = "detection.jpeg_quality"
KEY_WIDTH = "detection.max_width"
DEFAULT_QUALITY = 70  # detection.jpeg_quality
DEFAULT_WIDTH = 960  # detection.max_width
KEY_CHECKS = "camera.checks_per_second"
KEY_SMOOTHING = "count.smoothing_seconds"
KEY_HOLD = "count.state_hold_seconds"
KEY_COUNT_BY = "zone.count_by"
KEY_BODY_OVERLAP = "zone.body_overlap"
KEY_KIND = "zone.type"  # watch or ignore (D51); people in `ignore` areas are never counted
DEFAULT_COUNT_BY = "feet"  # zone.count_by
DEFAULT_BODY_OVERLAP = 0.3  # zone.body_overlap
KEY_MODEL = "detect.model"
KEY_MIN_CONFIDENCE = "detect.min_confidence"
KEY_MIN_HEIGHT = "detect.min_person_height"
KEY_HEAD_BLUR = "privacy.head_blur"
KEY_CONNECT = "camera.connect_timeout_seconds"
KEY_READ = "camera.read_timeout_seconds"
KEY_FIRST_WAIT = "camera.reconnect_first_wait_seconds"
KEY_MAX_WAIT = "camera.reconnect_max_wait_seconds"
KEY_POLL = "vision.config_poll_seconds"
KEY_STILL_WINDOW = "still.window_seconds"
KEY_STILL_LIMIT = "still.move_limit"
KEY_KEEP_LOST = "track.keep_lost_seconds"
KEY_START = "track.start_confidence"
KEY_OVERLAP = "track.match_overlap"
KEY_BLOCKED = "health.blocked_enabled"
KEY_BLOCKED_AMOUNT = "health.blocked_amount"
KEY_BLOCKED_SECONDS = "health.blocked_seconds"
KEY_LEARN_VIEW = "health.learn_view_from"
DEFAULT_BLOCKED_AMOUNT = "medium"
KEY_ZONE_CHECKS = "zone.min_checks_per_second"
DEFAULT_STILL_WINDOW = 4.0  # still.window_seconds
DEFAULT_STILL_LIMIT = 0.05  # still.move_limit
DEFAULT_KEEP_LOST = 2.0  # track.keep_lost_seconds
DEFAULT_POLL_SECONDS = 5.0  # vision.config_poll_seconds
KEY_STRIP_FRAMES = "incident.strip_frames"
KEY_STRIP_WIDTH = "incident.strip_max_width"
DEFAULT_CONNECT_SECONDS = 10.0
KEY_COOLDOWN = "rules.cooldown_minutes"
KEY_CLEAR_AFTER = "rules.clear_after_seconds"
DEFAULT_COOLDOWN_MINUTES = 30  # rules.cooldown_minutes (D45)
DEFAULT_CLEAR_AFTER_SECONDS = 60  # rules.clear_after_seconds (D45)
DEFAULT_READ_SECONDS = 10.0
DEFAULT_FIRST_WAIT_SECONDS = 2.0
DEFAULT_MAX_WAIT_SECONDS = 60.0
# registry key -> HealthConfig field (docs/SETTINGS.md section 12); the registry defaults match HealthConfig.
HEALTH_KEYS = {
    "health.no_frame_seconds": "no_frame_seconds",
    "health.frozen_seconds": "frozen_seconds",
    "health.dark_level": "dark_level",
    "health.dark_seconds": "dark_seconds",
    "health.blur_ratio": "blur_ratio",
    "health.blur_seconds": "blur_seconds",
    "health.moved_level": "moved_level",
    "health.moved_seconds": "moved_seconds",
    "health.recover_seconds": "recover_seconds",
}
# Catch-up after Sampati was off (D53): registry key -> CatchupConfig field, same defaults.
CATCHUP_KEYS = {
    "recovery.enabled": "enabled",
    "recovery.min_gap_seconds": "min_gap_seconds",
    "recovery.max_catchup_hours": "max_hours",
    "recovery.load_percent": "load_percent",
    "recovery.margin_seconds": "margin_seconds",
}
SETTING_KEYS = (
    KEY_BLOCKED,
    KEY_BLOCKED_AMOUNT,
    KEY_BLOCKED_SECONDS,
    KEY_LEARN_VIEW,
    KEY_CHECKS,
    KEY_QUALITY,
    KEY_WIDTH,
    KEY_SMOOTHING,
    KEY_HOLD,
    KEY_COUNT_BY,
    KEY_BODY_OVERLAP,
    KEY_KIND,
    KEY_MODEL,
    KEY_MIN_CONFIDENCE,
    KEY_MIN_HEIGHT,
    KEY_HEAD_BLUR,
    KEY_CONNECT,
    KEY_READ,
    KEY_FIRST_WAIT,
    KEY_MAX_WAIT,
    KEY_POLL,
    KEY_STILL_WINDOW,
    KEY_STILL_LIMIT,
    KEY_KEEP_LOST,
    KEY_START,
    KEY_OVERLAP,
    KEY_ZONE_CHECKS,
    KEY_COOLDOWN,
    KEY_CLEAR_AFTER,
    KEY_STRIP_FRAMES,
    KEY_STRIP_WIDTH,
    *HEALTH_KEYS,
    *CATCHUP_KEYS,
)
SETUP_TABLES = (
    "sites",
    "cameras",
    "config_versions",
    "zones",
    "zone_cameras",
    "rules",
    "setting_values",
    "permits",
    "provider_accounts",
    "site_feature_sets",
)
PUBLISHED = "published"
DEFAULT_TIMEZONE = "Asia/Kolkata"  # sites.timezone default; rule windows are read in it (D42)


@dataclass(frozen=True)
class SettingRow:
    key: str
    level: str
    target_id: uuid.UUID | None
    value: Any


def pick_setting(
    rows: Iterable[SettingRow],
    key: str,
    default: Any,
    camera_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
) -> Any:
    """Strongest level wins: zone, then camera, then site, then the default."""
    wanted = (("zone", zone_id), ("camera", camera_id), ("site", None))
    mine = [r for r in rows if r.key == key]
    for level, target in wanted:
        if level != "site" and target is None:
            continue
        for row in mine:
            if row.level == level and row.target_id == target:
                return row.value
    return default


@dataclass(frozen=True)
class CameraSetup:
    camera_id: uuid.UUID
    name: str
    source_kind: str
    file_path: str | None
    created_at: datetime
    checks_per_second: float
    model: str
    head_blur: bool
    health: HealthConfig = field(default_factory=HealthConfig)
    connect_timeout_seconds: float = DEFAULT_CONNECT_SECONDS
    read_timeout_seconds: float = DEFAULT_READ_SECONDS
    reconnect_first_wait_seconds: float = DEFAULT_FIRST_WAIT_SECONDS
    reconnect_max_wait_seconds: float = DEFAULT_MAX_WAIT_SECONDS
    feet_kept: int = DEFAULT_FEET_KEPT
    detection_quality: int = DEFAULT_QUALITY
    detection_max_width: int = DEFAULT_WIDTH
    still: StillConfig = field(
        default_factory=lambda: StillConfig(DEFAULT_STILL_WINDOW, DEFAULT_STILL_LIMIT, DEFAULT_KEEP_LOST)
    )
    strip: StripConfig = field(default_factory=StripConfig)
    host: str | None = None  # finds the camera's channel on the recorder (D53)
    stream_path: str | None = None
    people: PersonLimits = field(default_factory=PersonLimits)
    track: TrackConfig = field(default_factory=TrackConfig)
    blocked: BlockedConfig = field(default_factory=BlockedConfig)


@dataclass(frozen=True)
class Setup:
    site_id: uuid.UUID
    version_number: int
    cameras: list[CameraSetup]
    zones: list[ZoneDef]
    zone_smoothing: dict[str, float]
    rules: list[RuleDef]
    poll_seconds: float = DEFAULT_POLL_SECONDS
    zone_hold: dict[str, float] = field(default_factory=dict)
    timezone: str = DEFAULT_TIMEZONE
    catchup: CatchupConfig = field(default_factory=CatchupConfig)


def catchup_config(settings: Sequence[SettingRow]) -> CatchupConfig:
    base = CatchupConfig()
    values = {name: pick_setting(settings, key, getattr(base, name)) for key, name in CATCHUP_KEYS.items()}
    return replace(base, **values)


def health_config(settings: Sequence[SettingRow], camera_id: uuid.UUID) -> HealthConfig:
    """Health thresholds with camera overrides applied; anything unset keeps the checker default."""
    base = HealthConfig()
    values = {
        field_name: float(pick_setting(settings, key, getattr(base, field_name), camera_id))
        for key, field_name in HEALTH_KEYS.items()
    }
    return replace(base, **values)  # type: ignore[arg-type]


def still_config(settings: Sequence[SettingRow], camera_id: uuid.UUID) -> StillConfig:
    return StillConfig(
        window_seconds=float(pick_setting(settings, KEY_STILL_WINDOW, DEFAULT_STILL_WINDOW, camera_id)),
        move_limit=float(pick_setting(settings, KEY_STILL_LIMIT, DEFAULT_STILL_LIMIT, camera_id)),
        keep_lost_seconds=float(pick_setting(settings, KEY_KEEP_LOST, DEFAULT_KEEP_LOST, camera_id)),
    )


def blocked_config(settings: Sequence[SettingRow], camera_id: uuid.UUID, given: bool) -> BlockedConfig:
    """`given` is whether the site has this feature at all (D68)."""
    base = BlockedConfig()
    amount = str(pick_setting(settings, KEY_BLOCKED_AMOUNT, DEFAULT_BLOCKED_AMOUNT, camera_id))
    return BlockedConfig(
        enabled=given and bool(pick_setting(settings, KEY_BLOCKED, base.enabled, camera_id)),
        share=SHARES.get(amount, base.share),
        seconds=float(pick_setting(settings, KEY_BLOCKED_SECONDS, base.seconds, camera_id)),
        learn_from=int(pick_setting(settings, KEY_LEARN_VIEW, base.learn_from, camera_id)),
    )


def person_limits(settings: Sequence[SettingRow], camera_id: uuid.UUID) -> PersonLimits:
    base = PersonLimits()
    return PersonLimits(
        min_confidence=float(pick_setting(settings, KEY_MIN_CONFIDENCE, base.min_confidence, camera_id)),
        min_height=float(pick_setting(settings, KEY_MIN_HEIGHT, base.min_height, camera_id)),
    )


def track_config(settings: Sequence[SettingRow], camera_id: uuid.UUID) -> TrackConfig:
    base = TrackConfig()
    return TrackConfig(
        start_confidence=float(pick_setting(settings, KEY_START, base.start_confidence, camera_id)),
        match_overlap=float(pick_setting(settings, KEY_OVERLAP, base.match_overlap, camera_id)),
        keep_lost_seconds=float(pick_setting(settings, KEY_KEEP_LOST, base.keep_lost_seconds, camera_id)),
    )


def checks_for(settings: Sequence[SettingRow], camera_id: uuid.UUID, zone_keys: Sequence[uuid.UUID]) -> float:
    """The camera's own checks per second, or more when one of its zones asks for more."""
    own = float(pick_setting(settings, KEY_CHECKS, DEFAULT_CHECKS_PER_SECOND, camera_id))
    asked = [float(pick_setting(settings, KEY_ZONE_CHECKS, 0.0, zone_id=key)) for key in zone_keys]
    return max([own, *asked])


def zone_def(row: Any, camera_ids: Sequence[uuid.UUID]) -> ZoneDef:
    return ZoneDef(
        zone_id=str(row.zone_key),
        name=row.name,
        polygon=tuple(Point(x=p["x"], y=p["y"]) for p in row.polygon),
        camera_ids=tuple(str(c) for c in sorted(camera_ids)),
        # A zone is only an area (D51): its limits come from its rules (apply_rule_limits), not the row.
        min_people=0,
        max_people=None,
    )


def _sold(grants: dict[str, signed.Grant] | None, rule: RuleDef) -> bool:
    """A rule of a use case the site does not have is left out, as the API leaves it out (D73)."""
    return signed.may_run(grants, rule.use_case_id, rule.measure, rule.compare.value, rule.value)


def _readable(table: Table) -> list[Any]:
    """Every column except the camera password (the vision role may not read it, D30)."""
    return [c for c in table.c if c.name != "password_enc"]


class SetupReader:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._tables: dict[str, Table] = {}

    async def connect(self) -> None:
        metadata = MetaData()
        async with self._engine.connect() as conn:
            await conn.run_sync(lambda c: metadata.reflect(c, only=list(SETUP_TABLES)))
        self._tables = dict(metadata.tables)

    async def first_site_id(self) -> uuid.UUID | None:
        sites = self._tables["sites"]
        async with self._engine.connect() as conn:
            found = await conn.scalar(select(sites.c.id).order_by(sites.c.created_at).limit(1))
        return uuid.UUID(str(found)) if found is not None else None

    async def _latest_version(self, conn: Any, site_id: uuid.UUID) -> Any:
        cv = self._tables["config_versions"]
        query = (
            select(cv.c.id, cv.c.number)
            .where(cv.c.site_id == site_id, cv.c.status == PUBLISHED)
            .order_by(cv.c.number.desc())
            .limit(1)
        )
        return (await conn.execute(query)).first()

    async def latest_number(self, site_id: uuid.UUID) -> int | None:
        async with self._engine.connect() as conn:
            version = await self._latest_version(conn, site_id)
        return None if version is None else int(version.number)

    async def enabled_camera_ids(self, site_id: uuid.UUID) -> frozenset[uuid.UUID]:
        """Ids of the cameras switched on right now (a cheap look, for the poll)."""
        cams = self._tables["cameras"]
        async with self._engine.connect() as conn:
            rows = await conn.execute(
                select(cams.c.id).where(
                    cams.c.site_id == site_id, cams.c.enabled.is_(True), cams.c.deleted_at.is_(None)
                )
            )
        return frozenset(uuid.UUID(str(r.id)) for r in rows)

    async def settings_stamp(self, site_id: uuid.UUID) -> tuple[int, str]:
        """How many vision settings are stored and when the newest changed (a cheap look, for the poll).

        A save changes the time; a reset to the default removes a row, so the count changes. The site's
        features are in it too, so switching one on or off is picked up the same way.
        """
        sv = self._tables["setting_values"]
        query = select(func.count(), func.max(sv.c.updated_at)).where(
            sv.c.site_id == site_id, sv.c.key.in_(SETTING_KEYS)
        )
        async with self._engine.connect() as conn:
            row = (await conn.execute(query)).one()
            given = await self.features(conn, site_id)
            _, listed = await self._signed(conn, site_id)
        return int(row[0]), f"{row[1]} {sorted(given)} {listed['number'] if listed else None}"

    async def site_timezone(self, site_id: uuid.UUID) -> str:
        sites = self._tables["sites"]
        async with self._engine.connect() as conn:
            found = await conn.scalar(select(sites.c.timezone).where(sites.c.id == site_id))
        return str(found) if found else DEFAULT_TIMEZONE

    async def open_permit_zones(self, site_id: uuid.UUID, now: datetime) -> frozenset[str]:
        """Zone keys with a permit to work open right now (a cheap look, for the poll, D43).

        Open means not closed and not past its end time, so expiry needs no job. When it was opened is not
        compared: the database clock may be a little ahead, and a fresh permit must count at once.
        """
        permits = self._tables["permits"]
        return await self._permit_zones(site_id, permits.c.closed_at.is_(None), permits.c.valid_until > now)

    async def permit_zones_at(self, site_id: uuid.UUID, moment: datetime) -> frozenset[str]:
        """Zone keys whose permit was open at a moment in the past, for the catch-up (D53)."""
        permits = self._tables["permits"]
        return await self._permit_zones(
            site_id,
            permits.c.opened_at <= moment,
            or_(permits.c.closed_at.is_(None), permits.c.closed_at > moment),
            permits.c.valid_until > moment,
        )

    async def _permit_zones(self, site_id: uuid.UUID, *where: Any) -> frozenset[str]:
        permits = self._tables["permits"]
        query = select(permits.c.zone_key).where(permits.c.site_id == site_id, *where)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return frozenset(str(r.zone_key) for r in rows)

    async def load_rules(self, site_id: uuid.UUID) -> tuple[int, list[RuleDef]] | None:
        """The newest published version number and its rules, or None when nothing is published."""
        rules = self._tables["rules"]
        async with self._engine.connect() as conn:
            version = await self._latest_version(conn, site_id)
            if version is None:
                return None
            rows = (
                await conn.execute(select(rules.c.body).where(rules.c.config_version_id == version.id))
            ).all()
            given = await self.features(conn, site_id)
            grants = signed.grants_of((await self._signed(conn, site_id))[1])
        found = [r for r in (RuleDef.model_validate(row.body) for row in rows) if _sold(grants, r)]
        kit = "ppe" in given
        return int(version.number), [r for r in found if kit or r.measure != PPE_MEASURE]

    async def _signed(self, conn: Any, site_id: uuid.UUID) -> tuple[bool, dict[str, Any] | None]:
        """(is there an Aivaura login, the newest list that counts)."""
        login, lists = self._tables["provider_accounts"], self._tables["site_feature_sets"]
        public_key = await conn.scalar(select(login.c.public_key).limit(1))
        if public_key is None:
            return False, None
        query = select(lists.c.number, lists.c.body, lists.c.signature).order_by(lists.c.number.desc())
        rows = [(r.number, r.body, r.signature) for r in await conn.execute(query.limit(LISTS_TRIED))]
        return True, signed.newest(public_key, rows, str(site_id))

    async def features(self, conn: Any, site_id: uuid.UUID) -> frozenset[str]:
        """The switchable features this site has (D68). Without Aivaura's login on the PC, all of them."""
        managed, good = await self._signed(conn, site_id)
        if not managed:
            return SWITCHED
        today = datetime.now().date()
        return frozenset(name for name in SWITCHED if signed.has(good, name, today))

    async def _settings(self, conn: Any, site_id: uuid.UUID) -> list[SettingRow]:
        sv = self._tables["setting_values"]
        query = select(sv.c.key, sv.c.level, sv.c.target_id, sv.c.value).where(
            sv.c.site_id == site_id, sv.c.key.in_(SETTING_KEYS)
        )
        return [SettingRow(r.key, r.level, r.target_id, r.value) for r in (await conn.execute(query)).all()]

    async def load(self, site_id: uuid.UUID) -> Setup | None:
        """Cameras, zones and rules of the newest published version, or None when nothing is published."""
        cams, zones_t, zc = self._tables["cameras"], self._tables["zones"], self._tables["zone_cameras"]
        async with self._engine.connect() as conn:
            version = await self._latest_version(conn, site_id)
            if version is None:
                return None
            cam_rows = (
                await conn.execute(
                    select(*_readable(cams)).where(
                        cams.c.site_id == site_id,
                        cams.c.enabled.is_(True),
                        cams.c.deleted_at.is_(None),
                    )
                )
            ).all()
            zone_rows = (
                await conn.execute(select(zones_t).where(zones_t.c.config_version_id == version.id))
            ).all()
            links = (await conn.execute(select(zc.c.zone_id, zc.c.camera_id))).all()
            settings = await self._settings(conn, site_id)
            given = await self.features(conn, site_id)
        loaded = await self.load_rules(site_id)
        assert loaded is not None
        setup = build_setup(
            site_id, int(version.number), cam_rows, zone_rows, links, settings, loaded[1], given
        )
        return replace(setup, timezone=await self.site_timezone(site_id))


def build_setup(
    site_id: uuid.UUID,
    number: int,
    cam_rows: Sequence[Any],
    zone_rows: Sequence[Any],
    links: Sequence[Any],
    settings: Sequence[SettingRow],
    rules: list[RuleDef],
    given: frozenset[str] = SWITCHED,
) -> Setup:
    """Pure: rows in, `Setup` out."""
    keys = {row.id: row.zone_key for row in zone_rows}
    on_camera = [(keys[link.zone_id], link.camera_id) for link in links if link.zone_id in keys]
    cameras = [
        CameraSetup(
            camera_id=c.id,
            name=c.name,
            source_kind=c.source_kind,
            file_path=c.file_path,
            created_at=c.created_at,
            checks_per_second=checks_for(settings, c.id, [k for k, cam in on_camera if cam == c.id]),
            model=str(pick_setting(settings, KEY_MODEL, DEFAULT_MODEL, c.id)),
            head_blur=bool(pick_setting(settings, KEY_HEAD_BLUR, DEFAULT_HEAD_BLUR, c.id)),
            health=health_config(settings, c.id),
            connect_timeout_seconds=float(pick_setting(settings, KEY_CONNECT, DEFAULT_CONNECT_SECONDS, c.id)),
            read_timeout_seconds=float(pick_setting(settings, KEY_READ, DEFAULT_READ_SECONDS, c.id)),
            reconnect_first_wait_seconds=float(
                pick_setting(settings, KEY_FIRST_WAIT, DEFAULT_FIRST_WAIT_SECONDS, c.id)
            ),
            reconnect_max_wait_seconds=float(
                pick_setting(settings, KEY_MAX_WAIT, DEFAULT_MAX_WAIT_SECONDS, c.id)
            ),
            feet_kept=int(pick_setting(settings, KEY_FEET, DEFAULT_FEET_KEPT, c.id)),
            detection_quality=int(pick_setting(settings, KEY_QUALITY, DEFAULT_QUALITY, c.id)),
            detection_max_width=int(pick_setting(settings, KEY_WIDTH, DEFAULT_WIDTH, c.id)),
            still=still_config(settings, c.id),
            strip=StripConfig(
                int(pick_setting(settings, KEY_STRIP_FRAMES, DEFAULT_STRIP_FRAMES, c.id)),
                int(pick_setting(settings, KEY_STRIP_WIDTH, DEFAULT_STRIP_WIDTH, c.id)),
            ),
            host=getattr(c, "host", None),
            stream_path=getattr(c, "sub_path", None),
            people=person_limits(settings, c.id),
            track=track_config(settings, c.id),
            blocked=blocked_config(settings, c.id, "blocked" in given),
        )
        for c in cam_rows
    ]
    known = {c.camera_id for c in cameras}
    zones: list[ZoneDef] = []
    smoothing: dict[str, float] = {}
    hold: dict[str, float] = {}
    for row in zone_rows:
        cam_ids = [link.camera_id for link in links if link.zone_id == row.id and link.camera_id in known]
        if not cam_ids:
            log.warning("zone %s has no enabled camera, skipped", row.zone_key)
            continue
        zone = zone_def(row, cam_ids)
        owner = uuid.UUID(zone.camera_ids[0])
        by = str(pick_setting(settings, KEY_COUNT_BY, DEFAULT_COUNT_BY, owner, row.zone_key))
        overlap = float(pick_setting(settings, KEY_BODY_OVERLAP, DEFAULT_BODY_OVERLAP, owner, row.zone_key))
        stored = pick_setting(settings, KEY_KIND, None, owner, row.zone_key)
        zone = zone.model_copy(
            update={
                "count_by": "body" if by == "body" else "feet",
                "body_overlap": overlap,
                "kind": read_kind(stored),
            }
        )
        zones.append(zone)
        smoothing[zone.zone_id] = float(
            pick_setting(settings, KEY_SMOOTHING, DEFAULT_SMOOTHING_SECONDS, owner, row.zone_key)
        )
        hold[zone.zone_id] = float(
            pick_setting(settings, KEY_HOLD, DEFAULT_HOLD_SECONDS, owner, row.zone_key)
        )
    poll = float(pick_setting(settings, KEY_POLL, DEFAULT_POLL_SECONDS))
    rules = fill_limits(
        rules,
        float(pick_setting(settings, KEY_COOLDOWN, DEFAULT_COOLDOWN_MINUTES)),
        float(pick_setting(settings, KEY_CLEAR_AFTER, DEFAULT_CLEAR_AFTER_SECONDS)),
    )
    limited = apply_rule_limits(zones, rules)
    return Setup(
        site_id,
        number,
        cameras,
        limited,
        smoothing,
        rules,
        poll,
        hold,
        catchup=catchup_config(settings),
    )
