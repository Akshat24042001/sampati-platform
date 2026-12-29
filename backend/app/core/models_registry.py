"""Import every module's models here so Alembic sees them in Base.metadata."""

from __future__ import annotations

import backend.app.modules.access.models
import backend.app.modules.ai_look.models
import backend.app.modules.alerts.models
import backend.app.modules.cameras.models
import backend.app.modules.features.models
import backend.app.modules.health.models
import backend.app.modules.incidents.models
import backend.app.modules.logs.models
import backend.app.modules.permits.models
import backend.app.modules.ppe.models
import backend.app.modules.rules.models
import backend.app.modules.settings.models
import backend.app.modules.training.models
import backend.app.modules.use_cases.models
import backend.app.modules.zones.models  # noqa: F401
from backend.app.core import site_models  # noqa: F401
