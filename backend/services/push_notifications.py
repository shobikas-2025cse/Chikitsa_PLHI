"""Lock-screen-safe hospital reminder notification builder and VAPID Web Push delivery."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from pywebpush import WebPushException, webpush

from backend.config import Settings

logger = logging.getLogger(__name__)


def _format_due_date(due_at: str | None) -> str | None:
    if not due_at:
        return None
    try:
        dt = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y")
    except ValueError:
        return None


def build_hospital_notification_content(
    *,
    hospital_name: str,
    has_linked_appointment: bool,
    linked_reminder_title: str | None = None,
    linked_reminder_due_at: str | None = None,
    has_approved_doctor_brief: bool,
    notify_on_arrival: bool,
    notify_doctor_brief: bool,
    notify_upcoming_appointment: bool,
) -> tuple[str, str]:
    """Compose a helpful notification with ZERO sensitive medical details on lock screens."""
    title = f"Chikitsa Reminder: Near {hospital_name}"
    parts: list[str] = []

    appt_detail = ""
    if has_linked_appointment and linked_reminder_title:
        due_str = _format_due_date(linked_reminder_due_at)
        appt_detail = f" ({linked_reminder_title}{f' on {due_str}' if due_str else ''})"

    if notify_on_arrival:
        if has_linked_appointment:
            parts.append(
                f"You are near {hospital_name}. Remember your scheduled follow-up appointment{appt_detail}."
            )
        else:
            parts.append(f"You are near {hospital_name}.")
    elif notify_upcoming_appointment and has_linked_appointment:
        parts.append(
            f"Your hospital appointment at {hospital_name}{appt_detail} is coming up. Please check your appointment details."
        )

    if notify_doctor_brief and has_approved_doctor_brief:
        parts.append("Remember to carry your medical records and review your approved AI Doctor Brief.")
    elif notify_on_arrival:
        parts.append("Remember to carry your medical records.")

    if not parts:
        parts.append(f"You are near {hospital_name}. Open Chikitsa to review your visit checklist.")

    return title, " ".join(parts)


async def deliver_web_push_to_subscriptions(
    *,
    subscriptions: list[dict[str, Any]],
    title: str,
    body: str,
    url_path: str,
    settings: Settings,
) -> tuple[str, list[str]]:
    """Send Web Push via VAPID to active subscriptions; return (status, expired_endpoints)."""
    active = [s for s in subscriptions if s.get("active", True)]
    if not active:
        return "no_subscription", []

    if not settings.vapid_private_key.strip() or not settings.vapid_public_key.strip():
        logger.warning("VAPID keys not configured; skipping Web Push network delivery")
        return "skipped", []

    payload_json = json.dumps({"title": title, "body": body, "url": url_path})
    expired_endpoints: list[str] = []
    any_sent = False
    any_failed = False

    for sub in active:
        sub_info = {
            "endpoint": sub["endpoint"],
            "keys": {"p256dh": sub["p256dh"], "auth": sub["auth_secret"]},
        }
        try:
            webpush(
                subscription_info=sub_info,
                data=payload_json,
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_subject},
                ttl=300,
            )
            any_sent = True
        except WebPushException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            if status_code in {404, 410}:
                expired_endpoints.append(sub["endpoint"])
            else:
                any_failed = True
                logger.warning(
                    "Web Push delivery failed",
                    extra={"extra_fields": {"status_code": status_code}},
                )
        except Exception:
            any_failed = True
            logger.warning("Unexpected Web Push error")

    if any_sent:
        return "sent", expired_endpoints
    return ("failed" if any_failed else "no_subscription"), expired_endpoints
