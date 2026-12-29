"""Permission names (blueprint 9.1). The role to permission seed is in migration 0003."""

from __future__ import annotations

TODAY_VIEW = "today.view"
LIVE_VIEW = "live.view"
REPORTS_VIEW = "reports.view"
INCIDENTS_VIEW = "incidents.view"
INCIDENTS_ACT = "incidents.act"
INCIDENTS_ACKNOWLEDGE = "incidents.acknowledge"
INCIDENTS_MARK = "incidents.mark"
CAMERAS_MANAGE = "cameras.manage"
CAMERAS_VIEW = "cameras.view"
CAMERAS_EDIT = "cameras.edit"
CAMERAS_DETECTION_VIEW = "cameras.detection_view"
ZONES_MANAGE = "zones.manage"
RULES_MANAGE = "rules.manage"
PERMITS_VIEW = "permits.view"
PERMITS_MANAGE = "permits.manage"
PPE_MANAGE = "ppe.manage"
TRAINING_MANAGE = "training.manage"
SHIFTS_MANAGE = "shifts.manage"
SETTINGS_MANAGE = "settings.manage"
SETTINGS_VIEW = "settings.view"
SETTINGS_EDIT = "settings.edit"
USERS_MANAGE = "users.manage"
ROLES_MANAGE = "roles.manage"
AUDIT_VIEW = "audit.view"
SUPPORT_ACCESS = "support.access"
# Only Aivaura's own role has this one, so it is not in ALL_PERMISSIONS (what an Owner has).
PROVIDER_MANAGE = "provider.manage"

ALL_PERMISSIONS = frozenset(
    {
        TODAY_VIEW,
        LIVE_VIEW,
        REPORTS_VIEW,
        INCIDENTS_VIEW,
        INCIDENTS_ACT,
        INCIDENTS_ACKNOWLEDGE,
        INCIDENTS_MARK,
        CAMERAS_MANAGE,
        CAMERAS_VIEW,
        CAMERAS_EDIT,
        CAMERAS_DETECTION_VIEW,
        ZONES_MANAGE,
        RULES_MANAGE,
        PERMITS_VIEW,
        PERMITS_MANAGE,
        PPE_MANAGE,
        TRAINING_MANAGE,
        SHIFTS_MANAGE,
        SETTINGS_MANAGE,
        SETTINGS_VIEW,
        SETTINGS_EDIT,
        USERS_MANAGE,
        ROLES_MANAGE,
        AUDIT_VIEW,
        SUPPORT_ACCESS,
    }
)

OWNER = "Owner"
ADMIN = "Admin"
SUPERVISOR = "Supervisor"
VIEWER = "Viewer"
SUPPORT = "Support"
PROVIDER = "Provider"
