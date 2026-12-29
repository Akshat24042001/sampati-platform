"""Every adjustable value, declared once (docs/SETTINGS.md sections 1 to 5 and 12).

Phase 1 and 2 keys only. Shapes, working hours and colours are zone data, not settings.
Labels and help text live in `backend/app/modules/settings/lang/en.json`.
"""

from __future__ import annotations

from backend.app.core.setting_def import Kind, Level, Permission, SettingDef, SettingType, Value
from contracts.vision import ZONE_KINDS

_LEVEL_LETTERS: dict[str, Level] = {"S": "site", "C": "camera", "Z": "zone", "R": "rule"}


def _d(
    key: str,
    type_: SettingType,
    default: Value | None,
    levels: str,
    *,
    lo: float | None = None,
    hi: float | None = None,
    choices: tuple[str, ...] = (),
    perm: Permission = "admin",
    kind: Kind = "immediate",
    risky: bool = False,
) -> SettingDef:
    return SettingDef(
        key=key,
        type=type_,
        default=default,
        levels=tuple(_LEVEL_LETTERS[c] for c in levels),
        minimum=lo,
        maximum=hi,
        choices=choices,
        permission=perm,
        kind=kind,
        risky=risky,
    )


_LANGUAGES = ("en", "hi", "gu", "mr", "bn", "ta", "te", "kn", "ml", "pa", "or", "as")
_STREAMS = ("sub", "main")
_D: Kind = "draft"

SETTING_DEFS: tuple[SettingDef, ...] = (
    # 1. Cameras and video
    _d("camera.enabled", "bool", True, "C"),
    _d("camera.source", "enum", "direct", "C", choices=("direct", "recorder"), kind=_D),
    _d("camera.detection_stream", "enum", "sub", "SC", choices=_STREAMS, kind=_D),
    _d("camera.checks_per_second", "float", 2.0, "SC", lo=0.5, hi=10, kind=_D),
    _d("camera.connect_timeout_seconds", "int", 10, "SC", lo=2, hi=60),
    _d("camera.test_timeout_seconds", "int", 10, "S", lo=2, hi=60),
    _d("camera.read_timeout_seconds", "int", 10, "SC", lo=2, hi=60),
    _d("camera.reconnect_first_wait_seconds", "int", 2, "S", lo=1, hi=30),
    _d("camera.reconnect_max_wait_seconds", "int", 60, "S", lo=10, hi=600),
    # Camera status on the screens (D67): how long a drop reads "Reconnecting", and when a line is "weak".
    _d("camera.reconnect_grace_seconds", "int", 60, "S", lo=10, hi=600),
    _d("camera.weak_drops", "int", 3, "S", lo=2, hi=50),
    _d("camera.weak_minutes", "int", 30, "S", lo=5, hi=240),
    _d("live.stream", "enum", "sub", "SC", choices=_STREAMS),
    _d("live.pause_off_screen", "bool", True, "S"),
    # Language of the screens and alerts (D61). `frontend/src/lib/i18n.ts` lists the same codes.
    _d("look.language", "enum", "en", "S", choices=_LANGUAGES),
    # Heads in saved pictures and the Detection view (D60). Off lets a person see helmets; Owner only.
    _d("privacy.head_blur", "bool", True, "SC", perm="owner", risky=True),
    # 2. Detection
    _d(
        "detect.model",
        "enum",
        "nano",
        "SC",
        choices=("nano", "small", "medium", "large"),
        kind=_D,
        risky=True,
    ),
    _d("detect.runtime", "enum", "auto", "S", choices=("auto", "nvidia", "intel", "cpu"), kind=_D),
    _d("detect.min_confidence", "float", 0.40, "SCZ", lo=0.10, hi=0.95, kind=_D),
    _d("detect.min_person_height", "float", 0.04, "SC", lo=0.01, hi=0.50, kind=_D),
    _d("detect.batch_cameras", "enum", "auto", "S", choices=("auto", "off")),
    _d("detection.jpeg_quality", "int", 70, "SC", lo=30, hi=95),
    _d("detection.max_width", "int", 960, "SC", lo=320, hi=1920),
    # 3. Following people (tracking). Defaults are the tracker's own (vision/track/bytetrack.py).
    _d("track.keep_lost_seconds", "float", 2.0, "SC", lo=0.5, hi=10, kind=_D),
    _d("track.start_confidence", "float", 0.6, "SC", lo=0.1, hi=0.9, kind=_D),
    _d("track.match_overlap", "float", 0.1, "SC", lo=0.05, hi=0.9, kind=_D),
    # 4. Zones and counting
    _d("zone.type", "enum", "watch", "Z", choices=ZONE_KINDS, kind=_D),
    _d("zone.min_people", "int", 1, "Z", lo=0, hi=200, kind=_D),
    _d("zone.max_people", "int", None, "Z", lo=0, hi=200, kind=_D),
    _d("zone.min_checks_per_second", "float", 0.0, "Z", lo=0, hi=10, kind=_D),
    _d("zone.count_by", "enum", "feet", "SCZ", choices=("feet", "body"), kind=_D),
    _d("zone.body_overlap", "float", 0.3, "SCZ", lo=0.05, hi=1.0, kind=_D),
    _d("zone.feet_dots_kept", "int", 200, "S", lo=10, hi=2000),
    _d("count.smoothing_seconds", "float", 3.0, "SCZ", lo=1, hi=30, kind=_D),
    _d("count.state_hold_seconds", "float", 4.0, "SCZ", lo=0, hi=60, kind=_D),
    # People not moving in a zone (D34, D37): zone-level count only, nothing per person is kept.
    _d("still.window_seconds", "int", 4, "SC", lo=2, hi=600, kind=_D),
    _d("still.move_limit", "float", 0.05, "SC", lo=0.01, hi=0.3, kind=_D),
    # Safety kit check, Preview (D34, D38): zone-level count of people missing an item, nothing per person.
    _d("ppe.check_seconds", "int", 5, "S", lo=2, hi=600),
    _d("ppe.min_score", "float", 0.30, "S", lo=0.05, hi=0.95),
    _d("ppe.max_people_per_check", "int", 4, "S", lo=1, hi=20),
    # Training pictures (D48), Owner only: unblurred cut-outs on this PC, deleted after keep_days.
    _d("training.keep_days", "int", 30, "S", lo=1, hi=90, perm="owner"),
    _d("training.every_seconds", "int", 30, "S", lo=2, hi=3600, perm="owner"),
    _d("training.max_pictures", "int", 500, "S", lo=10, hi=5000, perm="owner"),
    _d("training.max_people_per_picture", "int", 4, "S", lo=1, hi=20, perm="owner"),
    _d("training.upload_max_mb", "int", 10, "S", lo=1, hi=50, perm="owner"),
    _d("count.partly_seen", "enum", "use_other", "Z", choices=("use_other", "unknown"), kind=_D),
    # 5. Camera health ("Can't see")
    _d("health.no_frame_seconds", "int", 10, "SC", lo=3, hi=120, kind=_D),
    _d("health.frozen_seconds", "int", 30, "SC", lo=5, hi=600, kind=_D),
    _d("health.dark_level", "int", 18, "SC", lo=0, hi=255, kind=_D),
    _d("health.dark_seconds", "int", 15, "SC", lo=5, hi=600, kind=_D),
    _d("health.blur_ratio", "float", 0.35, "SC", lo=0.05, hi=0.9, kind=_D),
    _d("health.blur_seconds", "int", 30, "SC", lo=5, hi=600, kind=_D),
    _d("health.moved_level", "float", 0.75, "SC", lo=0.1, hi=0.95, kind=_D),
    _d("health.moved_seconds", "int", 60, "SC", lo=10, hi=1800, kind=_D),
    _d("health.recover_seconds", "int", 5, "SC", lo=1, hi=120, kind=_D),
    _d("health.alert_after_seconds", "int", 60, "SC", lo=10, hi=3600),
    # Something in front of the camera (D70). Small is about a quarter of the view, large more than half.
    _d("health.blocked_enabled", "bool", True, "SC"),
    _d("health.blocked_amount", "enum", "medium", "SC", choices=("small", "medium", "large")),
    _d("health.blocked_seconds", "int", 60, "SC", lo=20, hi=1800),
    # The AI second look at a blocked camera (D70). Works only with a key from the provider page.
    _d("health.ai_look_per_day", "int", 20, "S", lo=0, hi=500),
    _d("health.ai_look_timeout_seconds", "int", 15, "S", lo=3, hi=60),
    _d("health.rupees_per_dollar", "float", 92.5, "S", lo=1, hi=1000),
    # Set by the "new normal view" button, as the time it was pressed. Not shown in the lists.
    _d("health.learn_view_from", "int", 0, "C", lo=0, hi=4_000_000_000),
    # 10. Local buffer (blueprint 3.5)
    _d("buffer.enabled", "bool", True, "SC"),
    _d("buffer.keep_hours", "int", 24, "S", lo=1, hi=168),
    _d("buffer.min_free_disk_gb", "int", 20, "S", lo=5, hi=500),
    # Catch-up after Sampati was off (D53). `vision.catchup.plan.CatchupConfig` holds the same defaults.
    _d("recovery.enabled", "bool", True, "S"),
    _d("recovery.min_gap_seconds", "int", 30, "S", lo=5, hi=600),
    _d("recovery.max_catchup_hours", "int", 72, "S", lo=0, hi=168),
    _d("recovery.load_percent", "int", 50, "S", lo=10, hi=100),
    _d("recovery.margin_seconds", "int", 30, "S", lo=5, hi=120),
    # 8. Alerts (Telegram D39, WhatsApp D63). The telegram_* limits below hold for both.
    _d("alert.telegram_enabled", "bool", True, "S"),
    _d("alert.whatsapp_enabled", "bool", False, "S"),
    _d("alert.telegram_poll_seconds", "int", 5, "S", lo=2, hi=60),
    _d("alert.telegram_max_age_minutes", "int", 30, "S", lo=1, hi=1440),
    _d("alert.telegram_timeout_seconds", "int", 10, "S", lo=2, hi=60),
    _d("alert.telegram_retry_wait_seconds", "int", 10, "S", lo=2, hi=600),
    _d("alert.telegram_photo_wait_seconds", "int", 5, "S", lo=0, hi=60),
    _d("alert.telegram_send_cleared", "bool", False, "S"),
    # Alert limits (D45): Telegram messages per hour, high priority always, one summary of the rest.
    _d("alert.telegram_max_per_hour", "int", 10, "S", lo=1, hi=200),
    _d("alert.telegram_high_always", "bool", True, "S"),
    _d("alert.telegram_summary_minutes", "int", 60, "S", lo=15, hi=1440),
    # Picture strip of an alert (A-11): blurred frames over the waiting time, kept in memory until it fires.
    _d("incident.strip_frames", "int", 4, "S", lo=3, hi=5),
    _d("incident.strip_max_width", "int", 640, "S", lo=320, hi=1280),
    # 6. Rules: permits to work (D43)
    _d("permits.max_hours", "int", 8, "S", lo=1, hi=72),
    # Rules: defaults for a rule that leaves them empty (D45)
    _d("rules.cooldown_minutes", "int", 30, "S", lo=0, hi=1440),
    _d("rules.clear_after_seconds", "int", 60, "S", lo=0, hi=3600),
    # 13. System
    _d("vision.config_poll_seconds", "int", 5, "S", lo=1, hi=60),
    _d("versions.camera_wait_seconds", "int", 30, "S", lo=10, hi=300),
    _d("reports.max_days", "int", 92, "S", lo=1, hi=366),
    # 12. Access (Owner only)
    _d("access.session_minutes", "int", 30, "S", lo=5, hi=480, perm="owner"),
    _d("access.token_minutes", "int", 15, "S", lo=5, hi=60, perm="owner"),
    _d("access.refresh_days", "int", 7, "S", lo=1, hi=30, perm="owner"),
    _d("access.lockout_attempts", "int", 5, "S", lo=3, hi=10, perm="owner"),
    _d("access.lockout_minutes", "int", 15, "S", lo=5, hi=1440, perm="owner"),
    _d("access.support_enabled", "bool", False, "S", perm="owner", risky=True),
    _d("access.support_hours", "int", 4, "S", lo=1, hi=72, perm="owner"),
)
