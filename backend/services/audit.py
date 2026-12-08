"""Non-PHI security & DPDP privacy audit logging helper."""

from __future__ import annotations

import logging
from typing import Any

from backend.services.store import DataStore

logger = logging.getLogger(__name__)


async def record_audit_event(
    store: DataStore,
    *,
    user_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    outcome: str = "success",
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist a non-PHI audit record without failing the request on telemetry issues."""
    safe_meta = metadata or {}
    try:
        await store.write_audit_log(
            {
                "user_id": user_id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "outcome": outcome,
                "metadata": safe_meta,
            }
        )
    except Exception:
        logger.warning(
            "Failed to write audit event",
            extra={"extra_fields": {"action": action, "resource_type": resource_type}},
        )
