"""API models for the alert apps."""

from __future__ import annotations

from pydantic import BaseModel

from backend.app.modules.alerts.config import AlertApp


class AlertAppOut(BaseModel):
    app: AlertApp
    enabled: bool
    # False until Aivaura has filled in the account details. The reply never says which one is missing.
    ready: bool
