"""Data store abstraction for Supabase PostgREST/Storage and isolated in-memory testing."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException, status

from backend.config import Settings
from backend.services.deterministic_rules import evaluate_verified_event


class StoreUnavailableError(Exception):
    """Raised when the database or storage backend cannot be reached."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


class DataStore(Protocol):
    """Repository interface shared between production Supabase store and test store."""

    async def ping(self) -> bool: ...
    async def check_and_increment_ai_quota(self, user_id: str, daily_limit: int) -> None: ...
    async def has_active_consent(self, user_id: str, consent_type: str) -> bool: ...
    async def record_consent(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def list_consents(self, user_id: str) -> list[dict[str, Any]]: ...
    async def withdraw_consent(self, user_id: str, consent_type: str) -> int: ...
    async def upload_object(self, storage_path: str, payload: bytes, mime_type: str) -> None: ...
    async def create_signed_url(self, storage_path: str, expires_in: int) -> str: ...
    async def create_document(self, owner_user_id: str, doc: dict[str, Any]) -> dict[str, Any]: ...
    async def update_document_status(self, owner_user_id: str, document_id: str, status_val: str) -> None: ...
    async def list_documents(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]: ...
    async def get_document(self, owner_user_id: str, document_id: str) -> dict[str, Any] | None: ...
    async def create_job(self, owner_user_id: str, job_type: str, resource_id: str) -> dict[str, Any]: ...
    async def update_job(self, job_id: str, status_val: str, error_message: str | None = None) -> None: ...
    async def get_job(self, owner_user_id: str, job_id: str) -> dict[str, Any] | None: ...
    async def create_extraction(self, owner_user_id: str, extraction: dict[str, Any]) -> dict[str, Any]: ...
    async def get_extraction(self, owner_user_id: str, extraction_id: str) -> dict[str, Any] | None: ...
    async def verify_or_reject_extraction(
        self,
        owner_user_id: str,
        extraction_id: str,
        action: str,
        event_type: str,
        title: str,
        event_date: date,
        summary_text: str | None,
        verified_json: dict[str, Any],
    ) -> dict[str, Any]: ...
    async def list_timeline_events(
        self, owner_user_id: str, limit: int, offset: int, verified_only: bool
    ) -> tuple[list[dict[str, Any]], int]: ...
    async def create_reminder(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def list_reminders(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]: ...
    async def list_alerts(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]: ...
    async def acknowledge_alert(self, owner_user_id: str, alert_id: str) -> dict[str, Any] | None: ...
    async def create_share_link(
        self,
        owner_user_id: str,
        family_member_id: str | None,
        scope: str,
        included_event_ids: list[str],
        expires_in_hours: int,
    ) -> dict[str, Any]: ...
    async def list_share_links(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]: ...
    async def revoke_share_link(self, owner_user_id: str, share_id: str) -> dict[str, Any] | None: ...
    async def get_public_share_summary(self, raw_token: str) -> dict[str, Any] | None: ...
    async def export_user_data(self, owner_user_id: str) -> dict[str, Any]: ...
    async def delete_user_account(self, owner_user_id: str) -> tuple[int, dict[str, int]]: ...
    async def write_audit_log(self, entry: dict[str, Any]) -> None: ...
    async def list_confirmed_medications(self, owner_user_id: str) -> list[dict[str, Any]]: ...
    async def get_medication_for_linking(self, owner_user_id: str, medication_id: str) -> dict[str, Any]: ...
    async def verify_profile_belongs_to_user(self, owner_user_id: str, profile_id: str) -> bool: ...
    async def create_symptom_log(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def list_symptom_logs(
        self,
        owner_user_id: str,
        *,
        limit: int,
        offset: int,
        severity: str | None = None,
        entry_type: str | None = None,
        medication_id: str | None = None,
        from_dt: datetime | None = None,
        to_dt: datetime | None = None,
        q: str | None = None,
        profile_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]: ...
    async def get_symptom_log(self, owner_user_id: str, symptom_id: str) -> dict[str, Any] | None: ...
    async def update_symptom_log(
        self, owner_user_id: str, symptom_id: str, payload: dict[str, Any]
    ) -> dict[str, Any] | None: ...
    async def delete_symptom_log(self, owner_user_id: str, symptom_id: str) -> bool: ...
    async def get_symptom_summary(self, owner_user_id: str) -> dict[str, Any]: ...
    async def get_symptom_trends(
        self,
        owner_user_id: str,
        *,
        from_date: date,
        to_date: date,
        bucket: str,
        tz_name: str,
    ) -> list[dict[str, Any]]: ...
    async def fetch_patient_longitudinal_records(
        self, owner_user_id: str, profile_id: str | None = None
    ) -> dict[str, Any]: ...
    async def create_doctor_brief(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def list_doctor_briefs(
        self, owner_user_id: str, limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]: ...
    async def get_doctor_brief(self, owner_user_id: str, brief_id: str) -> dict[str, Any] | None: ...
    async def approve_doctor_brief(
        self, owner_user_id: str, brief_id: str, notes: str | None
    ) -> dict[str, Any] | None: ...
    async def verify_reminder_belongs_to_user(self, owner_user_id: str, reminder_id: str) -> str | None: ...
    async def create_hospital_location(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def list_hospital_locations(self, owner_user_id: str) -> list[dict[str, Any]]: ...
    async def get_hospital_location(self, owner_user_id: str, location_id: str) -> dict[str, Any] | None: ...
    async def update_hospital_location(
        self, owner_user_id: str, location_id: str, payload: dict[str, Any]
    ) -> dict[str, Any] | None: ...
    async def update_hospital_geofence_state(
        self, owner_user_id: str, location_id: str, patch: dict[str, Any]
    ) -> None: ...
    async def delete_hospital_location(self, owner_user_id: str, location_id: str) -> bool: ...
    async def get_location_settings(self, owner_user_id: str) -> dict[str, Any]: ...
    async def upsert_location_settings(self, owner_user_id: str, patch: dict[str, Any]) -> dict[str, Any]: ...
    async def upsert_push_subscription(
        self, owner_user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]: ...
    async def deactivate_push_subscription(self, owner_user_id: str, endpoint: str) -> bool: ...
    async def list_active_push_subscriptions(self, owner_user_id: str) -> list[dict[str, Any]]: ...
    async def create_location_event(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def list_location_events(
        self, owner_user_id: str, limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]: ...
    async def has_approved_doctor_brief(self, owner_user_id: str) -> bool: ...


class InMemoryStore:
    """Thread-safe in-memory repository for unit/security/load tests (never for production)."""

    def __init__(self) -> None:
        self.profiles: dict[str, dict[str, Any]] = {}
        self.family_members: dict[str, dict[str, Any]] = {}
        self.consents: list[dict[str, Any]] = []
        self.documents: dict[str, dict[str, Any]] = {}
        self.storage_objects: dict[str, bytes] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.extractions: dict[str, dict[str, Any]] = {}
        self.timeline_events: dict[str, dict[str, Any]] = {}
        self.reminders: dict[str, dict[str, Any]] = {}
        self.alerts: dict[str, dict[str, Any]] = {}
        self.share_links: dict[str, dict[str, Any]] = {}
        self.ai_quotas: dict[tuple[str, str], int] = {}
        self.audit_logs: list[dict[str, Any]] = []
        self.symptom_logs: dict[str, dict[str, Any]] = {}
        self.doctor_briefs: dict[str, dict[str, Any]] = {}
        self.hospital_locations: dict[str, dict[str, Any]] = {}
        self.location_settings: dict[str, dict[str, Any]] = {}
        self.push_subscriptions: dict[str, dict[str, Any]] = {}
        self.location_events: dict[str, dict[str, Any]] = {}

    async def ping(self) -> bool:
        return True

    async def check_and_increment_ai_quota(self, user_id: str, daily_limit: int) -> None:
        today = date.today().isoformat()
        key = (user_id, today)
        used = self.ai_quotas.get(key, 0)
        if used >= daily_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Daily AI extraction quota reached. Please try again tomorrow.",
            )
        self.ai_quotas[key] = used + 1

    async def has_active_consent(self, user_id: str, consent_type: str) -> bool:
        matching = [
            c for c in self.consents if c["user_id"] == user_id and c["consent_type"] == consent_type
        ]
        if not matching:
            return False
        latest = matching[-1]
        return bool(latest["granted"] and latest["withdrawn_at"] is None)

    async def record_consent(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        row = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            **payload,
            "granted_at": _iso(_utc_now()),
            "withdrawn_at": None,
        }
        self.consents.append(row)
        return row

    async def list_consents(self, user_id: str) -> list[dict[str, Any]]:
        return [c for c in reversed(self.consents) if c["user_id"] == user_id]

    async def withdraw_consent(self, user_id: str, consent_type: str) -> int:
        now = _iso(_utc_now())
        count = 0
        for item in self.consents:
            if (
                item["user_id"] == user_id
                and item["consent_type"] == consent_type
                and item["granted"]
                and item["withdrawn_at"] is None
            ):
                item["withdrawn_at"] = now
                count += 1
        return count

    async def upload_object(self, storage_path: str, payload: bytes, _mime_type: str) -> None:
        self.storage_objects[storage_path] = payload

    async def create_signed_url(self, storage_path: str, expires_in: int) -> str:
        if storage_path not in self.storage_objects:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file not found.")
        return f"https://storage.local.invalid/signed/{storage_path}?expires_in={expires_in}"

    async def create_document(self, owner_user_id: str, doc: dict[str, Any]) -> dict[str, Any]:
        doc_id = str(uuid.uuid4())
        row = {
            "id": doc_id,
            "owner_user_id": owner_user_id,
            "created_at": _iso(_utc_now()),
            "updated_at": _iso(_utc_now()),
            **doc,
        }
        self.documents[doc_id] = row
        return row

    async def update_document_status(self, owner_user_id: str, document_id: str, status_val: str) -> None:
        doc = self.documents.get(document_id)
        if doc and doc["owner_user_id"] == owner_user_id:
            doc["extraction_status"] = status_val
            doc["updated_at"] = _iso(_utc_now())

    async def list_documents(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        rows = [d for d in self.documents.values() if d["owner_user_id"] == owner_user_id]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def get_document(self, owner_user_id: str, document_id: str) -> dict[str, Any] | None:
        doc = self.documents.get(document_id)
        if not doc or doc["owner_user_id"] != owner_user_id:
            return None
        return doc

    async def create_job(self, owner_user_id: str, job_type: str, resource_id: str) -> dict[str, Any]:
        job_id = str(uuid.uuid4())
        now = _iso(_utc_now())
        row = {
            "id": job_id,
            "owner_user_id": owner_user_id,
            "job_type": job_type,
            "resource_id": resource_id,
            "status": "queued",
            "error_message": None,
            "created_at": now,
            "updated_at": now,
        }
        self.jobs[job_id] = row
        return row

    async def update_job(self, job_id: str, status_val: str, error_message: str | None = None) -> None:
        job = self.jobs.get(job_id)
        if job:
            job["status"] = status_val
            job["error_message"] = error_message
            job["updated_at"] = _iso(_utc_now())

    async def get_job(self, owner_user_id: str, job_id: str) -> dict[str, Any] | None:
        job = self.jobs.get(job_id)
        if not job or job["owner_user_id"] != owner_user_id:
            return None
        return job

    async def create_extraction(self, owner_user_id: str, extraction: dict[str, Any]) -> dict[str, Any]:
        ext_id = str(uuid.uuid4())
        now = _iso(_utc_now())
        row = {
            "id": ext_id,
            "owner_user_id": owner_user_id,
            "verification_status": "unverified",
            "verified_json": None,
            "verified_at": None,
            "error_code": None,
            "created_at": now,
            "updated_at": now,
            **extraction,
        }
        self.extractions[ext_id] = row
        return row

    async def get_extraction(self, owner_user_id: str, extraction_id: str) -> dict[str, Any] | None:
        ext = self.extractions.get(extraction_id)
        if not ext or ext["owner_user_id"] != owner_user_id:
            return None
        return ext

    async def verify_or_reject_extraction(
        self,
        owner_user_id: str,
        extraction_id: str,
        action: str,
        event_type: str,
        title: str,
        event_date: date,
        summary_text: str | None,
        verified_json: dict[str, Any],
    ) -> dict[str, Any]:
        ext = await self.get_extraction(owner_user_id, extraction_id)
        if not ext:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction not found.")

        now = _iso(_utc_now())
        if action == "reject":
            ext["verification_status"] = "rejected"
            ext["updated_at"] = now
            await self.update_document_status(owner_user_id, ext["document_id"], "rejected")
            return {"extraction": ext, "timeline_event": None, "alerts_created": []}

        ext["verification_status"] = "verified"
        ext["verified_json"] = verified_json
        ext["verified_by"] = owner_user_id
        ext["verified_at"] = now
        ext["updated_at"] = now
        await self.update_document_status(owner_user_id, ext["document_id"], "verified")

        doc = self.documents.get(ext["document_id"], {})
        event_id = str(uuid.uuid4())
        event = {
            "id": event_id,
            "owner_user_id": owner_user_id,
            "family_member_id": doc.get("family_member_id"),
            "source_document_id": ext["document_id"],
            "source_extraction_id": extraction_id,
            "event_type": event_type,
            "title": title,
            "event_date": event_date.isoformat(),
            "summary_text": summary_text,
            "metadata": verified_json,
            "is_verified": True,
            "created_at": now,
            "updated_at": now,
        }
        self.timeline_events[event_id] = event

        candidates = evaluate_verified_event(is_verified=True, verified_json=verified_json)
        created_alerts = []
        for candidate in candidates:
            alert_id = str(uuid.uuid4())
            alert = {
                "id": alert_id,
                "owner_user_id": owner_user_id,
                "family_member_id": doc.get("family_member_id"),
                "timeline_event_id": event_id,
                "rule_code": candidate.rule_code,
                "severity": candidate.severity,
                "message": candidate.message,
                "acknowledged": False,
                "created_at": now,
            }
            self.alerts[alert_id] = alert
            created_alerts.append(alert)

        return {"extraction": ext, "timeline_event": event, "alerts_created": created_alerts}

    async def list_timeline_events(
        self, owner_user_id: str, limit: int, offset: int, verified_only: bool
    ) -> tuple[list[dict[str, Any]], int]:
        rows = [
            e
            for e in self.timeline_events.values()
            if e["owner_user_id"] == owner_user_id and (not verified_only or e["is_verified"])
        ]
        rows.sort(key=lambda r: r["event_date"], reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def create_reminder(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        source_ext_id = payload.get("source_extraction_id")
        if source_ext_id:
            ext = await self.get_extraction(owner_user_id, source_ext_id)
            if not ext:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction not found.")
            if ext["verification_status"] != "verified":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot create a reminder from an unverified AI extraction.",
                )
        rem_id = str(uuid.uuid4())
        now = _iso(_utc_now())
        row = {
            "id": rem_id,
            "owner_user_id": owner_user_id,
            "status": "active",
            "created_by_rule": "user_confirmed",
            "created_at": now,
            "updated_at": now,
            **payload,
        }
        self.reminders[rem_id] = row
        return row

    async def list_reminders(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        rows = [r for r in self.reminders.values() if r["owner_user_id"] == owner_user_id]
        rows.sort(key=lambda r: r["due_at"])
        return rows[offset : offset + limit], len(rows)

    async def list_alerts(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        rows = [a for a in self.alerts.values() if a["owner_user_id"] == owner_user_id]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def acknowledge_alert(self, owner_user_id: str, alert_id: str) -> dict[str, Any] | None:
        alert = self.alerts.get(alert_id)
        if not alert or alert["owner_user_id"] != owner_user_id:
            return None
        alert["acknowledged"] = True
        return alert

    async def create_share_link(
        self,
        owner_user_id: str,
        family_member_id: str | None,
        scope: str,
        included_event_ids: list[str],
        expires_in_hours: int,
    ) -> dict[str, Any]:
        for event_id in included_event_ids:
            evt = self.timeline_events.get(event_id)
            if not evt or evt["owner_user_id"] != owner_user_id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Timeline event not found.")
            if not evt["is_verified"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only verified health records can be shared.",
                )

        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        share_id = str(uuid.uuid4())
        now = _utc_now()
        row = {
            "id": share_id,
            "owner_user_id": owner_user_id,
            "family_member_id": family_member_id,
            "token_hash": token_hash,
            "scope": scope,
            "included_event_ids": included_event_ids,
            "expires_at": _iso(now + timedelta(hours=expires_in_hours)),
            "revoked_at": None,
            "access_count": 0,
            "created_at": _iso(now),
        }
        self.share_links[share_id] = row
        return {**row, "share_token": raw_token}

    async def list_share_links(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        rows = [s for s in self.share_links.values() if s["owner_user_id"] == owner_user_id]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def revoke_share_link(self, owner_user_id: str, share_id: str) -> dict[str, Any] | None:
        link = self.share_links.get(share_id)
        if not link or link["owner_user_id"] != owner_user_id:
            return None
        if link["revoked_at"] is None:
            link["revoked_at"] = _iso(_utc_now())
        return link

    async def get_public_share_summary(self, raw_token: str) -> dict[str, Any] | None:
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        now = _utc_now()
        for link in self.share_links.values():
            if link["token_hash"] != token_hash:
                continue
            if link["revoked_at"] is not None:
                return None
            if datetime.fromisoformat(link["expires_at"]) <= now:
                return None
            link["access_count"] += 1
            owner_id = link["owner_user_id"]
            if link["scope"] == "selected_events" and link["included_event_ids"]:
                allowed = set(link["included_event_ids"])
                events = [
                    e
                    for e in self.timeline_events.values()
                    if e["owner_user_id"] == owner_id and e["is_verified"] and e["id"] in allowed
                ]
            else:
                events = [
                    e
                    for e in self.timeline_events.values()
                    if e["owner_user_id"] == owner_id and e["is_verified"]
                ]
            events.sort(key=lambda e: e["event_date"], reverse=True)
            return {"link": link, "events": events}
        return None

    async def export_user_data(self, owner_user_id: str) -> dict[str, Any]:
        return {
            "exported_at": _utc_now(),
            "data_region": "ap-south-1",
            "profile": self.profiles.get(owner_user_id),
            "family_members": [m for m in self.family_members.values() if m["owner_user_id"] == owner_user_id],
            "consent_records": [c for c in self.consents if c["user_id"] == owner_user_id],
            "documents": [d for d in self.documents.values() if d["owner_user_id"] == owner_user_id],
            "extractions": [e for e in self.extractions.values() if e["owner_user_id"] == owner_user_id],
            "timeline_events": [t for t in self.timeline_events.values() if t["owner_user_id"] == owner_user_id],
            "reminders": [r for r in self.reminders.values() if r["owner_user_id"] == owner_user_id],
            "alerts": [a for a in self.alerts.values() if a["owner_user_id"] == owner_user_id],
            "share_links": [
                {k: v for k, v in s.items() if k != "token_hash"}
                for s in self.share_links.values()
                if s["owner_user_id"] == owner_user_id
            ],
            "symptom_logs": [
                self._enrich_symptom(s)
                for s in self.symptom_logs.values()
                if s["user_id"] == owner_user_id
            ],
            "doctor_briefs": [
                b for b in self.doctor_briefs.values() if b["user_id"] == owner_user_id
            ],
            "hospital_locations": [
                h for h in self.hospital_locations.values() if h["user_id"] == owner_user_id
            ],
            "location_reminder_settings": self.location_settings.get(owner_user_id),
            "location_notification_events": [
                e for e in self.location_events.values() if e["user_id"] == owner_user_id
            ],
        }

    async def delete_user_account(self, owner_user_id: str) -> tuple[int, dict[str, int]]:
        storage_paths = [
            d["storage_path"] for d in self.documents.values() if d["owner_user_id"] == owner_user_id
        ]
        removed_files = 0
        for path in storage_paths:
            if path in self.storage_objects:
                del self.storage_objects[path]
                removed_files += 1

        def _purge_dict(table: dict[str, dict[str, Any]], key_field: str = "owner_user_id") -> int:
            ids = [k for k, v in table.items() if v.get(key_field) == owner_user_id]
            for k in ids:
                del table[k]
            return len(ids)

        counts = {
            "location_notification_events": _purge_dict(self.location_events, key_field="user_id"),
            "push_subscriptions": _purge_dict(self.push_subscriptions, key_field="user_id"),
            "hospital_locations": _purge_dict(self.hospital_locations, key_field="user_id"),
            "location_reminder_settings": 1 if self.location_settings.pop(owner_user_id, None) else 0,
            "doctor_briefs": _purge_dict(self.doctor_briefs, key_field="user_id"),
            "symptom_logs": _purge_dict(self.symptom_logs, key_field="user_id"),
            "share_links": _purge_dict(self.share_links),
            "alerts": _purge_dict(self.alerts),
            "reminders": _purge_dict(self.reminders),
            "timeline_events": _purge_dict(self.timeline_events),
            "extractions": _purge_dict(self.extractions),
            "documents": _purge_dict(self.documents),
            "background_jobs": _purge_dict(self.jobs),
            "family_members": _purge_dict(self.family_members),
            "profiles": 1 if self.profiles.pop(owner_user_id, None) else 0,
        }
        before_c = len(self.consents)
        self.consents = [c for c in self.consents if c["user_id"] != owner_user_id]
        counts["consent_records"] = before_c - len(self.consents)
        return removed_files, counts

    async def write_audit_log(self, entry: dict[str, Any]) -> None:
        self.audit_logs.append({"id": str(uuid.uuid4()), "created_at": _iso(_utc_now()), **entry})

    def _enrich_symptom(self, row: dict[str, Any]) -> dict[str, Any]:
        med_id = row.get("related_medication_id")
        med_name = row.get("related_medication_name")
        if med_id is None and med_name is None:
            med_active: bool | None = None
        elif med_id is None:
            med_active = False
        else:
            evt = self.timeline_events.get(med_id)
            med_active = bool(
                evt
                and evt.get("owner_user_id") == row["user_id"]
                and evt.get("event_type") == "medication"
                and evt.get("is_verified") is True
            )
        return {**row, "medication_is_active": med_active}

    async def list_confirmed_medications(self, owner_user_id: str) -> list[dict[str, Any]]:
        rows = [
            {
                "id": e["id"],
                "name": e["title"],
                "event_date": e["event_date"],
                "family_member_id": e.get("family_member_id"),
            }
            for e in self.timeline_events.values()
            if e["owner_user_id"] == owner_user_id
            and e["event_type"] == "medication"
            and e["is_verified"] is True
        ]
        rows.sort(key=lambda r: (r["event_date"], r["name"]), reverse=True)
        return rows

    async def get_medication_for_linking(self, owner_user_id: str, medication_id: str) -> dict[str, Any]:
        evt = self.timeline_events.get(medication_id)
        if not evt or evt["owner_user_id"] != owner_user_id or evt["event_type"] != "medication":
            return {"found": False, "confirmed": False, "name": None}
        return {
            "found": True,
            "confirmed": bool(evt.get("is_verified") is True),
            "name": evt["title"],
        }

    async def verify_profile_belongs_to_user(self, owner_user_id: str, profile_id: str) -> bool:
        fam = self.family_members.get(profile_id)
        return bool(fam and fam["owner_user_id"] == owner_user_id)

    async def create_symptom_log(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        sid = str(uuid.uuid4())
        now = _iso(_utc_now())
        row = {
            "id": sid,
            "user_id": owner_user_id,
            "created_at": now,
            "updated_at": now,
            **payload,
        }
        self.symptom_logs[sid] = row
        return self._enrich_symptom(row)

    async def list_symptom_logs(
        self,
        owner_user_id: str,
        *,
        limit: int,
        offset: int,
        severity: str | None = None,
        entry_type: str | None = None,
        medication_id: str | None = None,
        from_dt: datetime | None = None,
        to_dt: datetime | None = None,
        q: str | None = None,
        profile_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = [s for s in self.symptom_logs.values() if s["user_id"] == owner_user_id]
        if severity:
            rows = [s for s in rows if s["severity"] == severity]
        if entry_type:
            rows = [s for s in rows if s["entry_type"] == entry_type]
        if medication_id:
            rows = [s for s in rows if s.get("related_medication_id") == medication_id]
        if profile_id:
            rows = [s for s in rows if s.get("profile_id") == profile_id]
        if from_dt:
            rows = [s for s in rows if datetime.fromisoformat(s["occurred_at"]) >= from_dt]
        if to_dt:
            rows = [s for s in rows if datetime.fromisoformat(s["occurred_at"]) <= to_dt]
        if q:
            needle = q.lower()
            rows = [s for s in rows if needle in s["symptom_name"].lower()]
        rows.sort(key=lambda r: (datetime.fromisoformat(r["occurred_at"]), r["id"]), reverse=True)
        return [self._enrich_symptom(r) for r in rows[offset : offset + limit]], len(rows)

    async def get_symptom_log(self, owner_user_id: str, symptom_id: str) -> dict[str, Any] | None:
        row = self.symptom_logs.get(symptom_id)
        if not row or row["user_id"] != owner_user_id:
            return None
        return self._enrich_symptom(row)

    async def update_symptom_log(
        self, owner_user_id: str, symptom_id: str, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        row = self.symptom_logs.get(symptom_id)
        if not row or row["user_id"] != owner_user_id:
            return None
        row.update(payload)
        row["updated_at"] = _iso(_utc_now())
        return self._enrich_symptom(row)

    async def delete_symptom_log(self, owner_user_id: str, symptom_id: str) -> bool:
        row = self.symptom_logs.get(symptom_id)
        if not row or row["user_id"] != owner_user_id:
            return False
        del self.symptom_logs[symptom_id]
        return True

    async def get_symptom_summary(self, owner_user_id: str) -> dict[str, Any]:
        rows = [s for s in self.symptom_logs.values() if s["user_id"] == owner_user_id]
        cutoff = _utc_now() - timedelta(days=30)
        last_30 = sum(1 for r in rows if datetime.fromisoformat(r["occurred_at"]) >= cutoff)
        sev_counts = {
            "mild": sum(1 for r in rows if r["severity"] == "mild"),
            "moderate": sum(1 for r in rows if r["severity"] == "moderate"),
            "severe": sum(1 for r in rows if r["severity"] == "severe"),
        }
        grouped: dict[str, dict[str, Any]] = {}
        for r in rows:
            key = r["symptom_name"].lower()
            if key not in grouped:
                grouped[key] = {"symptom_name": r["symptom_name"], "count": 0}
            else:
                grouped[key]["symptom_name"] = min(grouped[key]["symptom_name"], r["symptom_name"])
            grouped[key]["count"] += 1
        top = sorted(grouped.values(), key=lambda x: (-x["count"], x["symptom_name"]))[:5]
        recent_rows = sorted(
            rows, key=lambda r: (datetime.fromisoformat(r["occurred_at"]), r["id"]), reverse=True
        )[:5]
        return {
            "total_entries": len(rows),
            "entries_last_30_days": last_30,
            "severity_counts": sev_counts,
            "top_symptoms": top,
            "recent_entries": [self._enrich_symptom(r) for r in recent_rows],
        }

    async def get_symptom_trends(
        self,
        owner_user_id: str,
        *,
        from_date: date,
        to_date: date,
        bucket: str,
        tz_name: str,
    ) -> list[dict[str, Any]]:
        tz = ZoneInfo(tz_name)

        def _bucket_start(d: date) -> date:
            if bucket == "day":
                return d
            if bucket == "week":
                return d - timedelta(days=d.weekday())
            return d.replace(day=1)

        def _next_bucket(d: date) -> date:
            if bucket == "day":
                return d + timedelta(days=1)
            if bucket == "week":
                return d + timedelta(days=7)
            if d.month == 12:
                return date(d.year + 1, 1, 1)
            return date(d.year, d.month + 1, 1)

        buckets: dict[date, dict[str, int]] = {}
        cur = _bucket_start(from_date)
        end_b = _bucket_start(to_date)
        while cur <= end_b:
            buckets[cur] = {"total_count": 0, "mild_count": 0, "moderate_count": 0, "severe_count": 0}
            cur = _next_bucket(cur)

        for row in self.symptom_logs.values():
            if row["user_id"] != owner_user_id:
                continue
            local_date = datetime.fromisoformat(row["occurred_at"]).astimezone(tz).date()
            if from_date <= local_date <= to_date:
                b = _bucket_start(local_date)
                if b in buckets:
                    buckets[b]["total_count"] += 1
                    buckets[b][f"{row['severity']}_count"] += 1

        return [{"bucket_start": b_date, **counts} for b_date, counts in sorted(buckets.items())]

    async def fetch_patient_longitudinal_records(
        self, owner_user_id: str, profile_id: str | None = None
    ) -> dict[str, Any]:
        def _match_profile(row: dict[str, Any], field: str = "family_member_id") -> bool:
            if profile_id is None:
                return True
            return row.get(field) == profile_id

        docs = [
            d
            for d in self.documents.values()
            if d["owner_user_id"] == owner_user_id and _match_profile(d)
        ]
        doc_ids = {d["id"] for d in docs}
        extractions = [
            e
            for e in self.extractions.values()
            if e["owner_user_id"] == owner_user_id and (profile_id is None or e["document_id"] in doc_ids)
        ]
        timeline = [
            t
            for t in self.timeline_events.values()
            if t["owner_user_id"] == owner_user_id and _match_profile(t)
        ]
        reminders = [
            r
            for r in self.reminders.values()
            if r["owner_user_id"] == owner_user_id and _match_profile(r)
        ]
        alerts = [
            a
            for a in self.alerts.values()
            if a["owner_user_id"] == owner_user_id and _match_profile(a)
        ]
        symptoms = [
            self._enrich_symptom(s)
            for s in self.symptom_logs.values()
            if s["user_id"] == owner_user_id and _match_profile(s, "profile_id")
        ]
        briefs = [
            b
            for b in self.doctor_briefs.values()
            if b["user_id"] == owner_user_id and _match_profile(b, "profile_id")
        ]
        briefs.sort(key=lambda b: (b["version"], b["generated_at"]), reverse=True)
        return {
            "profile": self.profiles.get(owner_user_id),
            "family_member": self.family_members.get(profile_id) if profile_id else None,
            "documents": docs,
            "extractions": extractions,
            "timeline_events": timeline,
            "reminders": reminders,
            "alerts": alerts,
            "symptom_logs": symptoms,
            "previous_briefs": briefs[:3],
        }

    async def create_doctor_brief(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        existing = [b for b in self.doctor_briefs.values() if b["user_id"] == owner_user_id]
        next_version = max((int(b["version"]) for b in existing), default=0) + 1
        bid = str(uuid.uuid4())
        now = _iso(_utc_now())
        row = {
            "id": bid,
            "user_id": owner_user_id,
            "version": next_version,
            "generated_at": now,
            "approved_at": None,
            "patient_consultation_notes": None,
            "created_at": now,
            "updated_at": now,
            **payload,
        }
        self.doctor_briefs[bid] = row
        return row

    async def list_doctor_briefs(
        self, owner_user_id: str, limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]:
        rows = [b for b in self.doctor_briefs.values() if b["user_id"] == owner_user_id]
        rows.sort(key=lambda b: (b["version"], b["generated_at"]), reverse=True)
        return rows[offset : offset + limit], len(rows)

    async def get_doctor_brief(self, owner_user_id: str, brief_id: str) -> dict[str, Any] | None:
        row = self.doctor_briefs.get(brief_id)
        if not row or row["user_id"] != owner_user_id:
            return None
        return row

    async def approve_doctor_brief(
        self, owner_user_id: str, brief_id: str, notes: str | None
    ) -> dict[str, Any] | None:
        row = self.doctor_briefs.get(brief_id)
        if not row or row["user_id"] != owner_user_id:
            return None
        now = _iso(_utc_now())
        row["status"] = "approved"
        row["approved_at"] = row["approved_at"] or now
        row["updated_at"] = now
        if notes is not None:
            row["patient_consultation_notes"] = notes
        return row

    def _enrich_hospital(self, owner_user_id: str, row: dict[str, Any]) -> dict[str, Any]:
        rem_id = row.get("linked_reminder_id")
        rem_title = None
        rem_due_at = None
        if rem_id and rem_id in self.reminders and self.reminders[rem_id]["owner_user_id"] == owner_user_id:
            rem_title = self.reminders[rem_id]["title"]
            rem_due_at = self.reminders[rem_id].get("due_at")
        return {**row, "linked_reminder_title": rem_title, "linked_reminder_due_at": rem_due_at}

    async def verify_reminder_belongs_to_user(self, owner_user_id: str, reminder_id: str) -> str | None:
        rem = self.reminders.get(reminder_id)
        if not rem or rem["owner_user_id"] != owner_user_id:
            return None
        return str(rem["title"])

    async def create_hospital_location(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        hid = str(uuid.uuid4())
        now = _iso(_utc_now())
        row = {
            "id": hid,
            "user_id": owner_user_id,
            "inside_geofence": False,
            "last_entered_at": None,
            "last_exited_at": None,
            "last_notified_at": None,
            "created_at": now,
            "updated_at": now,
            **payload,
        }
        self.hospital_locations[hid] = row
        return self._enrich_hospital(owner_user_id, row)

    async def list_hospital_locations(self, owner_user_id: str) -> list[dict[str, Any]]:
        rows = [h for h in self.hospital_locations.values() if h["user_id"] == owner_user_id]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return [self._enrich_hospital(owner_user_id, r) for r in rows]

    async def get_hospital_location(self, owner_user_id: str, location_id: str) -> dict[str, Any] | None:
        row = self.hospital_locations.get(location_id)
        if not row or row["user_id"] != owner_user_id:
            return None
        return self._enrich_hospital(owner_user_id, row)

    async def update_hospital_location(
        self, owner_user_id: str, location_id: str, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        row = self.hospital_locations.get(location_id)
        if not row or row["user_id"] != owner_user_id:
            return None
        row.update(payload)
        row["updated_at"] = _iso(_utc_now())
        return self._enrich_hospital(owner_user_id, row)

    async def update_hospital_geofence_state(
        self, owner_user_id: str, location_id: str, patch: dict[str, Any]
    ) -> None:
        row = self.hospital_locations.get(location_id)
        if row and row["user_id"] == owner_user_id:
            row.update(patch)
            row["updated_at"] = _iso(_utc_now())

    async def delete_hospital_location(self, owner_user_id: str, location_id: str) -> bool:
        row = self.hospital_locations.get(location_id)
        if not row or row["user_id"] != owner_user_id:
            return False
        del self.hospital_locations[location_id]
        return True

    async def get_location_settings(self, owner_user_id: str) -> dict[str, Any]:
        row = self.location_settings.get(owner_user_id)
        if not row:
            row = {
                "user_id": owner_user_id,
                "location_reminders_enabled": False,
                "consent_granted_at": None,
                "consent_revoked_at": None,
                "cooldown_minutes": 180,
                "notify_on_arrival": True,
                "notify_doctor_brief": True,
                "notify_upcoming_appointment": True,
                "updated_at": _iso(_utc_now()),
            }
            self.location_settings[owner_user_id] = row
        has_sub = any(
            s["user_id"] == owner_user_id and s.get("active", True)
            for s in self.push_subscriptions.values()
        )
        return {**row, "has_active_push_subscription": has_sub}

    async def upsert_location_settings(self, owner_user_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        cur = await self.get_location_settings(owner_user_id)
        cur.pop("has_active_push_subscription", None)
        cur.update(patch)
        cur["updated_at"] = _iso(_utc_now())
        self.location_settings[owner_user_id] = cur
        return await self.get_location_settings(owner_user_id)

    async def upsert_push_subscription(
        self, owner_user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        now = _iso(_utc_now())
        for existing in self.push_subscriptions.values():
            if existing["endpoint"] == payload["endpoint"]:
                if existing["user_id"] != owner_user_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Subscription endpoint cannot be reassigned across accounts.",
                    )
                existing.update({**payload, "active": True, "updated_at": now})
                return existing
        sid = str(uuid.uuid4())
        row = {"id": sid, "user_id": owner_user_id, "active": True, "created_at": now, "updated_at": now, **payload}
        self.push_subscriptions[sid] = row
        return row

    async def deactivate_push_subscription(self, owner_user_id: str, endpoint: str) -> bool:
        for existing in self.push_subscriptions.values():
            if existing["user_id"] == owner_user_id and existing["endpoint"] == endpoint:
                existing["active"] = False
                existing["updated_at"] = _iso(_utc_now())
                return True
        return False

    async def list_active_push_subscriptions(self, owner_user_id: str) -> list[dict[str, Any]]:
        return [
            s
            for s in self.push_subscriptions.values()
            if s["user_id"] == owner_user_id and s.get("active", True)
        ]

    async def create_location_event(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        eid = str(uuid.uuid4())
        row = {"id": eid, "user_id": owner_user_id, "created_at": _iso(_utc_now()), **payload}
        self.location_events[eid] = row
        hosp = self.hospital_locations.get(payload["hospital_location_id"])
        return {**row, "hospital_name": hosp["hospital_name"] if hosp else None}

    async def list_location_events(
        self, owner_user_id: str, limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]:
        rows = [e for e in self.location_events.values() if e["user_id"] == owner_user_id]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        enriched = []
        for r in rows[offset : offset + limit]:
            hosp = self.hospital_locations.get(r["hospital_location_id"])
            enriched.append({**r, "hospital_name": hosp["hospital_name"] if hosp else None})
        return enriched, len(rows)

    async def has_approved_doctor_brief(self, owner_user_id: str) -> bool:
        return any(
            b["user_id"] == owner_user_id and b["status"] == "approved"
            for b in self.doctor_briefs.values()
        )


class SupabaseStore:
    """Production Supabase REST + Storage repository using service-role backend credentials."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._base_url = settings.supabase_url.rstrip("/")
        self._headers = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
        }

    def _rest(self, table: str) -> str:
        return f"{self._base_url}/rest/v1/{table}"

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | list[tuple[str, str | int | float | bool | None]] | None = None,
        json_body: Any = None,
        extra_headers: dict[str, str] | None = None,
        content: bytes | None = None,
    ) -> httpx.Response:
        headers = dict(self._headers)
        if extra_headers:
            headers.update(extra_headers)
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.request(
                    method, url, params=params, json=json_body, headers=headers, content=content
                )
        except httpx.HTTPError as exc:
            raise StoreUnavailableError("Database connection failed") from exc
        if resp.status_code >= 500:
            raise StoreUnavailableError(f"Database upstream error {resp.status_code}")
        return resp

    async def ping(self) -> bool:
        if not self._base_url or not self._settings.supabase_service_role_key:
            return False
        try:
            resp = await self._request("GET", self._rest("profiles"), params={"select": "id", "limit": "1"})
            return resp.status_code < 500
        except StoreUnavailableError:
            return False

    async def check_and_increment_ai_quota(self, user_id: str, daily_limit: int) -> None:
        today = date.today().isoformat()
        resp = await self._request(
            "GET",
            self._rest("user_ai_quotas"),
            params={"user_id": f"eq.{user_id}", "quota_date": f"eq.{today}", "select": "ai_requests_count"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        current = int(rows[0]["ai_requests_count"]) if rows else 0
        if current >= daily_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Daily AI extraction quota reached. Please try again tomorrow.",
            )
        await self._request(
            "POST",
            self._rest("user_ai_quotas"),
            extra_headers={"Prefer": "resolution=merge-duplicates"},
            json_body={"user_id": user_id, "quota_date": today, "ai_requests_count": current + 1},
        )

    async def has_active_consent(self, user_id: str, consent_type: str) -> bool:
        resp = await self._request(
            "GET",
            self._rest("consent_records"),
            params={
                "user_id": f"eq.{user_id}",
                "consent_type": f"eq.{consent_type}",
                "order": "granted_at.desc",
                "limit": "1",
            },
        )
        rows = resp.json() if resp.status_code == 200 else []
        return bool(rows and rows[0]["granted"] and rows[0]["withdrawn_at"] is None)

    async def record_consent(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            self._rest("consent_records"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"user_id": user_id, **payload},
        )
        resp.raise_for_status()
        return resp.json()[0]

    async def list_consents(self, user_id: str) -> list[dict[str, Any]]:
        resp = await self._request(
            "GET",
            self._rest("consent_records"),
            params={"user_id": f"eq.{user_id}", "order": "granted_at.desc"},
        )
        return resp.json() if resp.status_code == 200 else []

    async def withdraw_consent(self, user_id: str, consent_type: str) -> int:
        resp = await self._request(
            "PATCH",
            self._rest("consent_records"),
            params={
                "user_id": f"eq.{user_id}",
                "consent_type": f"eq.{consent_type}",
                "withdrawn_at": "is.null",
            },
            extra_headers={"Prefer": "return=representation"},
            json_body={"withdrawn_at": _iso(_utc_now())},
        )
        return len(resp.json()) if resp.status_code == 200 else 0

    async def upload_object(self, storage_path: str, payload: bytes, mime_type: str) -> None:
        bucket = self._settings.supabase_storage_bucket
        url = f"{self._base_url}/storage/v1/object/{bucket}/{storage_path}"
        resp = await self._request(
            "POST",
            url,
            extra_headers={"Content-Type": mime_type, "x-upsert": "false"},
            content=payload,
        )
        if resp.status_code >= 400:
            raise StoreUnavailableError("Private object upload failed")

    async def create_signed_url(self, storage_path: str, expires_in: int) -> str:
        bucket = self._settings.supabase_storage_bucket
        url = f"{self._base_url}/storage/v1/object/sign/{bucket}/{storage_path}"
        resp = await self._request("POST", url, json_body={"expiresIn": expires_in})
        if resp.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file not found.")
        resp.raise_for_status()
        signed_path = resp.json().get("signedURL", "")
        return f"{self._base_url}/storage/v1{signed_path}"

    async def create_document(self, owner_user_id: str, doc: dict[str, Any]) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            self._rest("documents"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"owner_user_id": owner_user_id, **doc},
        )
        resp.raise_for_status()
        return resp.json()[0]

    async def update_document_status(self, owner_user_id: str, document_id: str, status_val: str) -> None:
        await self._request(
            "PATCH",
            self._rest("documents"),
            params={"id": f"eq.{document_id}", "owner_user_id": f"eq.{owner_user_id}"},
            json_body={"extraction_status": status_val, "updated_at": _iso(_utc_now())},
        )

    async def list_documents(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        resp = await self._request(
            "GET",
            self._rest("documents"),
            params={
                "owner_user_id": f"eq.{owner_user_id}",
                "order": "created_at.desc",
                "limit": str(limit),
                "offset": str(offset),
            },
            extra_headers={"Prefer": "count=exact"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        total = int(resp.headers.get("Content-Range", "0/0").split("/")[-1])
        return rows, total

    async def get_document(self, owner_user_id: str, document_id: str) -> dict[str, Any] | None:
        resp = await self._request(
            "GET",
            self._rest("documents"),
            params={"id": f"eq.{document_id}", "owner_user_id": f"eq.{owner_user_id}"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return rows[0] if rows else None

    async def create_job(self, owner_user_id: str, job_type: str, resource_id: str) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            self._rest("background_jobs"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"owner_user_id": owner_user_id, "job_type": job_type, "resource_id": resource_id},
        )
        resp.raise_for_status()
        return resp.json()[0]

    async def update_job(self, job_id: str, status_val: str, error_message: str | None = None) -> None:
        await self._request(
            "PATCH",
            self._rest("background_jobs"),
            params={"id": f"eq.{job_id}"},
            json_body={"status": status_val, "error_message": error_message, "updated_at": _iso(_utc_now())},
        )

    async def get_job(self, owner_user_id: str, job_id: str) -> dict[str, Any] | None:
        resp = await self._request(
            "GET",
            self._rest("background_jobs"),
            params={"id": f"eq.{job_id}", "owner_user_id": f"eq.{owner_user_id}"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return rows[0] if rows else None

    async def create_extraction(self, owner_user_id: str, extraction: dict[str, Any]) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            self._rest("extractions"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"owner_user_id": owner_user_id, "verification_status": "unverified", **extraction},
        )
        resp.raise_for_status()
        return resp.json()[0]

    async def get_extraction(self, owner_user_id: str, extraction_id: str) -> dict[str, Any] | None:
        resp = await self._request(
            "GET",
            self._rest("extractions"),
            params={"id": f"eq.{extraction_id}", "owner_user_id": f"eq.{owner_user_id}"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return rows[0] if rows else None

    async def verify_or_reject_extraction(
        self,
        owner_user_id: str,
        extraction_id: str,
        action: str,
        event_type: str,
        title: str,
        event_date: date,
        summary_text: str | None,
        verified_json: dict[str, Any],
    ) -> dict[str, Any]:
        ext = await self.get_extraction(owner_user_id, extraction_id)
        if not ext:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction not found.")
        now = _iso(_utc_now())
        if action == "reject":
            resp = await self._request(
                "PATCH",
                self._rest("extractions"),
                params={"id": f"eq.{extraction_id}", "owner_user_id": f"eq.{owner_user_id}"},
                extra_headers={"Prefer": "return=representation"},
                json_body={"verification_status": "rejected", "updated_at": now},
            )
            await self.update_document_status(owner_user_id, ext["document_id"], "rejected")
            return {"extraction": resp.json()[0], "timeline_event": None, "alerts_created": []}

        ext_resp = await self._request(
            "PATCH",
            self._rest("extractions"),
            params={"id": f"eq.{extraction_id}", "owner_user_id": f"eq.{owner_user_id}"},
            extra_headers={"Prefer": "return=representation"},
            json_body={
                "verification_status": "verified",
                "verified_json": verified_json,
                "verified_by": owner_user_id,
                "verified_at": now,
                "updated_at": now,
            },
        )
        updated_ext = ext_resp.json()[0]
        await self.update_document_status(owner_user_id, ext["document_id"], "verified")
        doc = await self.get_document(owner_user_id, ext["document_id"]) or {}

        evt_resp = await self._request(
            "POST",
            self._rest("timeline_events"),
            extra_headers={"Prefer": "return=representation"},
            json_body={
                "owner_user_id": owner_user_id,
                "family_member_id": doc.get("family_member_id"),
                "source_document_id": ext["document_id"],
                "source_extraction_id": extraction_id,
                "event_type": event_type,
                "title": title,
                "event_date": event_date.isoformat(),
                "summary_text": summary_text,
                "metadata": verified_json,
                "is_verified": True,
            },
        )
        event = evt_resp.json()[0]
        created_alerts = []
        for candidate in evaluate_verified_event(is_verified=True, verified_json=verified_json):
            al_resp = await self._request(
                "POST",
                self._rest("alerts"),
                extra_headers={"Prefer": "return=representation"},
                json_body={
                    "owner_user_id": owner_user_id,
                    "family_member_id": doc.get("family_member_id"),
                    "timeline_event_id": event["id"],
                    "rule_code": candidate.rule_code,
                    "severity": candidate.severity,
                    "message": candidate.message,
                },
            )
            created_alerts.append(al_resp.json()[0])
        return {"extraction": updated_ext, "timeline_event": event, "alerts_created": created_alerts}

    async def list_timeline_events(
        self, owner_user_id: str, limit: int, offset: int, verified_only: bool
    ) -> tuple[list[dict[str, Any]], int]:
        params = {
            "owner_user_id": f"eq.{owner_user_id}",
            "order": "event_date.desc",
            "limit": str(limit),
            "offset": str(offset),
        }
        if verified_only:
            params["is_verified"] = "eq.true"
        resp = await self._request(
            "GET", self._rest("timeline_events"), params=params, extra_headers={"Prefer": "count=exact"}
        )
        rows = resp.json() if resp.status_code == 200 else []
        total = int(resp.headers.get("Content-Range", "0/0").split("/")[-1])
        return rows, total

    async def create_reminder(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        source_ext_id = payload.get("source_extraction_id")
        if source_ext_id:
            ext = await self.get_extraction(owner_user_id, source_ext_id)
            if not ext:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction not found.")
            if ext["verification_status"] != "verified":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot create a reminder from an unverified AI extraction.",
                )
        resp = await self._request(
            "POST",
            self._rest("reminders"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"owner_user_id": owner_user_id, **payload},
        )
        resp.raise_for_status()
        return resp.json()[0]

    async def list_reminders(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        resp = await self._request(
            "GET",
            self._rest("reminders"),
            params={
                "owner_user_id": f"eq.{owner_user_id}",
                "order": "due_at.asc",
                "limit": str(limit),
                "offset": str(offset),
            },
            extra_headers={"Prefer": "count=exact"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        total = int(resp.headers.get("Content-Range", "0/0").split("/")[-1])
        return rows, total

    async def list_alerts(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        resp = await self._request(
            "GET",
            self._rest("alerts"),
            params={
                "owner_user_id": f"eq.{owner_user_id}",
                "order": "created_at.desc",
                "limit": str(limit),
                "offset": str(offset),
            },
            extra_headers={"Prefer": "count=exact"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        total = int(resp.headers.get("Content-Range", "0/0").split("/")[-1])
        return rows, total

    async def acknowledge_alert(self, owner_user_id: str, alert_id: str) -> dict[str, Any] | None:
        resp = await self._request(
            "PATCH",
            self._rest("alerts"),
            params={"id": f"eq.{alert_id}", "owner_user_id": f"eq.{owner_user_id}"},
            extra_headers={"Prefer": "return=representation"},
            json_body={"acknowledged": True},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return rows[0] if rows else None

    async def create_share_link(
        self,
        owner_user_id: str,
        family_member_id: str | None,
        scope: str,
        included_event_ids: list[str],
        expires_in_hours: int,
    ) -> dict[str, Any]:
        if included_event_ids:
            events_resp = await self._request(
                "GET",
                self._rest("timeline_events"),
                params={
                    "owner_user_id": f"eq.{owner_user_id}",
                    "id": f"in.({','.join(included_event_ids)})",
                },
            )
            found = events_resp.json() if events_resp.status_code == 200 else []
            if len(found) != len(set(included_event_ids)):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Timeline event not found.")
            if any(not e["is_verified"] for e in found):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only verified health records can be shared.",
                )

        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = _iso(_utc_now() + timedelta(hours=expires_in_hours))
        resp = await self._request(
            "POST",
            self._rest("share_links"),
            extra_headers={"Prefer": "return=representation"},
            json_body={
                "owner_user_id": owner_user_id,
                "family_member_id": family_member_id,
                "token_hash": token_hash,
                "scope": scope,
                "included_event_ids": included_event_ids,
                "expires_at": expires_at,
            },
        )
        resp.raise_for_status()
        return {**resp.json()[0], "share_token": raw_token}

    async def list_share_links(self, owner_user_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        resp = await self._request(
            "GET",
            self._rest("share_links"),
            params={
                "owner_user_id": f"eq.{owner_user_id}",
                "order": "created_at.desc",
                "limit": str(limit),
                "offset": str(offset),
            },
            extra_headers={"Prefer": "count=exact"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        total = int(resp.headers.get("Content-Range", "0/0").split("/")[-1])
        return rows, total

    async def revoke_share_link(self, owner_user_id: str, share_id: str) -> dict[str, Any] | None:
        resp = await self._request(
            "PATCH",
            self._rest("share_links"),
            params={"id": f"eq.{share_id}", "owner_user_id": f"eq.{owner_user_id}"},
            extra_headers={"Prefer": "return=representation"},
            json_body={"revoked_at": _iso(_utc_now())},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return rows[0] if rows else None

    async def get_public_share_summary(self, raw_token: str) -> dict[str, Any] | None:
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        resp = await self._request(
            "GET",
            self._rest("share_links"),
            params={"token_hash": f"eq.{token_hash}", "revoked_at": "is.null"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        if not rows:
            return None
        link = rows[0]
        if datetime.fromisoformat(link["expires_at"]) <= _utc_now():
            return None
        await self._request(
            "PATCH",
            self._rest("share_links"),
            params={"id": f"eq.{link['id']}"},
            json_body={"access_count": int(link["access_count"]) + 1},
        )
        params: dict[str, str] = {
            "owner_user_id": f"eq.{link['owner_user_id']}",
            "is_verified": "eq.true",
            "order": "event_date.desc",
        }
        if link["scope"] == "selected_events" and link["included_event_ids"]:
            params["id"] = f"in.({','.join(link['included_event_ids'])})"
        evt_resp = await self._request("GET", self._rest("timeline_events"), params=params)
        return {"link": link, "events": evt_resp.json() if evt_resp.status_code == 200 else []}

    async def export_user_data(self, owner_user_id: str) -> dict[str, Any]:
        async def _all(table: str, user_col: str = "owner_user_id") -> list[dict[str, Any]]:
            resp = await self._request("GET", self._rest(table), params={user_col: f"eq.{owner_user_id}"})
            return resp.json() if resp.status_code == 200 else []

        profiles = await _all("profiles", "id")
        return {
            "exported_at": _utc_now(),
            "data_region": "ap-south-1",
            "profile": profiles[0] if profiles else None,
            "family_members": await _all("family_members"),
            "consent_records": await _all("consent_records", "user_id"),
            "documents": await _all("documents"),
            "extractions": await _all("extractions"),
            "timeline_events": await _all("timeline_events"),
            "reminders": await _all("reminders"),
            "alerts": await _all("alerts"),
            "share_links": await _all("share_links"),
            "symptom_logs": await _all("symptom_logs", "user_id"),
            "doctor_briefs": await _all("doctor_briefs", "user_id"),
            "hospital_locations": await _all("hospital_locations", "user_id"),
            "location_notification_events": await _all("location_notification_events", "user_id"),
        }

    async def delete_user_account(self, owner_user_id: str) -> tuple[int, dict[str, int]]:
        docs_resp = await self._request(
            "GET",
            self._rest("documents"),
            params={"owner_user_id": f"eq.{owner_user_id}", "select": "storage_path"},
        )
        paths = [row["storage_path"] for row in (docs_resp.json() if docs_resp.status_code == 200 else [])]
        removed_files = 0
        bucket = self._settings.supabase_storage_bucket
        if paths:
            del_resp = await self._request(
                "DELETE",
                f"{self._base_url}/storage/v1/object/{bucket}",
                json_body={"prefixes": paths},
            )
            if del_resp.status_code < 400:
                removed_files = len(paths)

        auth_del = await self._request("DELETE", f"{self._base_url}/auth/v1/admin/users/{owner_user_id}")
        auth_del.raise_for_status()
        return removed_files, {"auth_user_cascaded": 1}

    async def write_audit_log(self, entry: dict[str, Any]) -> None:
        await self._request("POST", self._rest("audit_logs"), json_body=entry)

    async def _enrich_supabase_symptoms(self, owner_user_id: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        med_ids = list({r["related_medication_id"] for r in rows if r.get("related_medication_id")})
        active_ids: set[str] = set()
        if med_ids:
            med_resp = await self._request(
                "GET",
                self._rest("timeline_events"),
                params={
                    "owner_user_id": f"eq.{owner_user_id}",
                    "event_type": "eq.medication",
                    "is_verified": "eq.true",
                    "id": f"in.({','.join(med_ids)})",
                    "select": "id",
                },
            )
            if med_resp.status_code == 200:
                active_ids = {m["id"] for m in med_resp.json()}
        enriched = []
        for r in rows:
            med_id = r.get("related_medication_id")
            med_name = r.get("related_medication_name")
            if med_id is None and med_name is None:
                med_active: bool | None = None
            elif med_id is None:
                med_active = False
            else:
                med_active = med_id in active_ids
            enriched.append({**r, "medication_is_active": med_active})
        return enriched

    async def list_confirmed_medications(self, owner_user_id: str) -> list[dict[str, Any]]:
        resp = await self._request(
            "GET",
            self._rest("timeline_events"),
            params={
                "owner_user_id": f"eq.{owner_user_id}",
                "event_type": "eq.medication",
                "is_verified": "eq.true",
                "order": "event_date.desc,title.asc",
                "select": "id,title,event_date,family_member_id",
            },
        )
        rows = resp.json() if resp.status_code == 200 else []
        return [
            {
                "id": r["id"],
                "name": r["title"],
                "event_date": r["event_date"],
                "family_member_id": r.get("family_member_id"),
            }
            for r in rows
        ]

    async def get_medication_for_linking(self, owner_user_id: str, medication_id: str) -> dict[str, Any]:
        resp = await self._request(
            "GET",
            self._rest("timeline_events"),
            params={
                "id": f"eq.{medication_id}",
                "owner_user_id": f"eq.{owner_user_id}",
                "event_type": "eq.medication",
                "select": "id,title,is_verified",
            },
        )
        rows = resp.json() if resp.status_code == 200 else []
        if not rows:
            return {"found": False, "confirmed": False, "name": None}
        return {
            "found": True,
            "confirmed": bool(rows[0].get("is_verified") is True),
            "name": rows[0]["title"],
        }

    async def verify_profile_belongs_to_user(self, owner_user_id: str, profile_id: str) -> bool:
        resp = await self._request(
            "GET",
            self._rest("family_members"),
            params={"id": f"eq.{profile_id}", "owner_user_id": f"eq.{owner_user_id}", "select": "id"},
        )
        return bool(resp.status_code == 200 and resp.json())

    async def create_symptom_log(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            self._rest("symptom_logs"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"user_id": owner_user_id, **payload},
        )
        resp.raise_for_status()
        enriched = await self._enrich_supabase_symptoms(owner_user_id, [resp.json()[0]])
        return enriched[0]

    async def list_symptom_logs(
        self,
        owner_user_id: str,
        *,
        limit: int,
        offset: int,
        severity: str | None = None,
        entry_type: str | None = None,
        medication_id: str | None = None,
        from_dt: datetime | None = None,
        to_dt: datetime | None = None,
        q: str | None = None,
        profile_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        params: list[tuple[str, str | int | float | bool | None]] = [
            ("user_id", f"eq.{owner_user_id}"),
            ("order", "occurred_at.desc,id.desc"),
            ("limit", str(limit)),
            ("offset", str(offset)),
        ]
        if severity:
            params.append(("severity", f"eq.{severity}"))
        if entry_type:
            params.append(("entry_type", f"eq.{entry_type}"))
        if medication_id:
            params.append(("related_medication_id", f"eq.{medication_id}"))
        if profile_id:
            params.append(("profile_id", f"eq.{profile_id}"))
        if from_dt:
            params.append(("occurred_at", f"gte.{from_dt.isoformat()}"))
        if to_dt:
            params.append(("occurred_at", f"lte.{to_dt.isoformat()}"))
        if q:
            escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            params.append(("symptom_name", f"ilike.*{escaped}*"))
        resp = await self._request(
            "GET",
            self._rest("symptom_logs"),
            params=params,
            extra_headers={"Prefer": "count=exact"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        total = int(resp.headers.get("Content-Range", "0/0").split("/")[-1])
        return await self._enrich_supabase_symptoms(owner_user_id, rows), total

    async def get_symptom_log(self, owner_user_id: str, symptom_id: str) -> dict[str, Any] | None:
        resp = await self._request(
            "GET",
            self._rest("symptom_logs"),
            params={"id": f"eq.{symptom_id}", "user_id": f"eq.{owner_user_id}"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        if not rows:
            return None
        enriched = await self._enrich_supabase_symptoms(owner_user_id, [rows[0]])
        return enriched[0]

    async def update_symptom_log(
        self, owner_user_id: str, symptom_id: str, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        resp = await self._request(
            "PATCH",
            self._rest("symptom_logs"),
            params={"id": f"eq.{symptom_id}", "user_id": f"eq.{owner_user_id}"},
            extra_headers={"Prefer": "return=representation"},
            json_body=payload,
        )
        rows = resp.json() if resp.status_code == 200 else []
        if not rows:
            return None
        enriched = await self._enrich_supabase_symptoms(owner_user_id, [rows[0]])
        return enriched[0]

    async def delete_symptom_log(self, owner_user_id: str, symptom_id: str) -> bool:
        resp = await self._request(
            "DELETE",
            self._rest("symptom_logs"),
            params={"id": f"eq.{symptom_id}", "user_id": f"eq.{owner_user_id}"},
            extra_headers={"Prefer": "return=representation"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return len(rows) > 0

    async def get_symptom_summary(self, owner_user_id: str) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            f"{self._base_url}/rest/v1/rpc/get_symptom_summary",
            json_body={"p_user_id": owner_user_id},
        )
        resp.raise_for_status()
        data = resp.json()
        recent = await self._enrich_supabase_symptoms(owner_user_id, data.get("recent_entries", []))
        data["recent_entries"] = recent
        return data

    async def get_symptom_trends(
        self,
        owner_user_id: str,
        *,
        from_date: date,
        to_date: date,
        bucket: str,
        tz_name: str,
    ) -> list[dict[str, Any]]:
        resp = await self._request(
            "POST",
            f"{self._base_url}/rest/v1/rpc/get_symptom_trends",
            json_body={
                "p_user_id": owner_user_id,
                "p_from": from_date.isoformat(),
                "p_to": to_date.isoformat(),
                "p_bucket": bucket,
                "p_timezone": tz_name,
            },
        )
        resp.raise_for_status()
        return resp.json()

    async def fetch_patient_longitudinal_records(
        self, owner_user_id: str, profile_id: str | None = None
    ) -> dict[str, Any]:
        async def _get(table: str, user_col: str = "owner_user_id", extra: dict[str, str] | None = None) -> list[dict[str, Any]]:
            params: dict[str, str] = {user_col: f"eq.{owner_user_id}"}
            if extra:
                params.update(extra)
            resp = await self._request("GET", self._rest(table), params=params)
            return resp.json() if resp.status_code == 200 else []

        prof_extra = {"family_member_id": f"eq.{profile_id}"} if profile_id else None
        docs = await _get("documents", extra=prof_extra)
        doc_ids = {d["id"] for d in docs}
        extractions = await _get("extractions")
        if profile_id:
            extractions = [e for e in extractions if e["document_id"] in doc_ids]
        timeline = await _get("timeline_events", extra=prof_extra)
        reminders = await _get("reminders", extra=prof_extra)
        alerts = await _get("alerts", extra=prof_extra)
        symptoms = await _get(
            "symptom_logs",
            user_col="user_id",
            extra={"profile_id": f"eq.{profile_id}"} if profile_id else None,
        )
        symptoms = await self._enrich_supabase_symptoms(owner_user_id, symptoms)
        brief_params: dict[str, str] = {"user_id": f"eq.{owner_user_id}", "order": "version.desc", "limit": "3"}
        if profile_id:
            brief_params["profile_id"] = f"eq.{profile_id}"
        briefs_resp = await self._request("GET", self._rest("doctor_briefs"), params=brief_params)
        profiles = await _get("profiles", user_col="id")
        fam_member = None
        if profile_id:
            fam_rows = await _get("family_members", extra={"id": f"eq.{profile_id}"})
            fam_member = fam_rows[0] if fam_rows else None
        return {
            "profile": profiles[0] if profiles else None,
            "family_member": fam_member,
            "documents": docs,
            "extractions": extractions,
            "timeline_events": timeline,
            "reminders": reminders,
            "alerts": alerts,
            "symptom_logs": symptoms,
            "previous_briefs": briefs_resp.json() if briefs_resp.status_code == 200 else [],
        }

    async def create_doctor_brief(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        latest_resp = await self._request(
            "GET",
            self._rest("doctor_briefs"),
            params={"user_id": f"eq.{owner_user_id}", "order": "version.desc", "limit": "1", "select": "version"},
        )
        latest_rows = latest_resp.json() if latest_resp.status_code == 200 else []
        next_version = int(latest_rows[0]["version"]) + 1 if latest_rows else 1
        resp = await self._request(
            "POST",
            self._rest("doctor_briefs"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"user_id": owner_user_id, "version": next_version, **payload},
        )
        resp.raise_for_status()
        return resp.json()[0]

    async def list_doctor_briefs(
        self, owner_user_id: str, limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]:
        resp = await self._request(
            "GET",
            self._rest("doctor_briefs"),
            params={
                "user_id": f"eq.{owner_user_id}",
                "order": "version.desc,generated_at.desc",
                "limit": str(limit),
                "offset": str(offset),
            },
            extra_headers={"Prefer": "count=exact"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        total = int(resp.headers.get("Content-Range", "0/0").split("/")[-1])
        return rows, total

    async def get_doctor_brief(self, owner_user_id: str, brief_id: str) -> dict[str, Any] | None:
        resp = await self._request(
            "GET",
            self._rest("doctor_briefs"),
            params={"id": f"eq.{brief_id}", "user_id": f"eq.{owner_user_id}"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return rows[0] if rows else None

    async def approve_doctor_brief(
        self, owner_user_id: str, brief_id: str, notes: str | None
    ) -> dict[str, Any] | None:
        existing = await self.get_doctor_brief(owner_user_id, brief_id)
        if not existing:
            return None
        now = _iso(_utc_now())
        patch_body: dict[str, Any] = {
            "status": "approved",
            "approved_at": existing.get("approved_at") or now,
            "updated_at": now,
        }
        if notes is not None:
            patch_body["patient_consultation_notes"] = notes
        resp = await self._request(
            "PATCH",
            self._rest("doctor_briefs"),
            params={"id": f"eq.{brief_id}", "user_id": f"eq.{owner_user_id}"},
            extra_headers={"Prefer": "return=representation"},
            json_body=patch_body,
        )
        rows = resp.json() if resp.status_code == 200 else []
        return rows[0] if rows else None

    async def _enrich_supabase_hospitals(self, owner_user_id: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rem_ids = list({r["linked_reminder_id"] for r in rows if r.get("linked_reminder_id")})
        rem_map: dict[str, dict[str, Any]] = {}
        if rem_ids:
            rem_resp = await self._request(
                "GET",
                self._rest("reminders"),
                params={
                    "owner_user_id": f"eq.{owner_user_id}",
                    "id": f"in.({','.join(rem_ids)})",
                    "select": "id,title,due_at",
                },
            )
            if rem_resp.status_code == 200:
                rem_map = {r["id"]: r for r in rem_resp.json()}
        return [
            {
                **r,
                "linked_reminder_title": rem_map.get(str(r["linked_reminder_id"]), {}).get("title")
                if r.get("linked_reminder_id")
                else None,
                "linked_reminder_due_at": rem_map.get(str(r["linked_reminder_id"]), {}).get("due_at")
                if r.get("linked_reminder_id")
                else None,
            }
            for r in rows
        ]

    async def verify_reminder_belongs_to_user(self, owner_user_id: str, reminder_id: str) -> str | None:
        resp = await self._request(
            "GET",
            self._rest("reminders"),
            params={"id": f"eq.{reminder_id}", "owner_user_id": f"eq.{owner_user_id}", "select": "id,title"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return str(rows[0]["title"]) if rows else None

    async def create_hospital_location(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            self._rest("hospital_locations"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"user_id": owner_user_id, **payload},
        )
        resp.raise_for_status()
        enriched = await self._enrich_supabase_hospitals(owner_user_id, [resp.json()[0]])
        return enriched[0]

    async def list_hospital_locations(self, owner_user_id: str) -> list[dict[str, Any]]:
        resp = await self._request(
            "GET",
            self._rest("hospital_locations"),
            params={"user_id": f"eq.{owner_user_id}", "order": "created_at.desc"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return await self._enrich_supabase_hospitals(owner_user_id, rows)

    async def get_hospital_location(self, owner_user_id: str, location_id: str) -> dict[str, Any] | None:
        resp = await self._request(
            "GET",
            self._rest("hospital_locations"),
            params={"id": f"eq.{location_id}", "user_id": f"eq.{owner_user_id}"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        if not rows:
            return None
        enriched = await self._enrich_supabase_hospitals(owner_user_id, [rows[0]])
        return enriched[0]

    async def update_hospital_location(
        self, owner_user_id: str, location_id: str, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        resp = await self._request(
            "PATCH",
            self._rest("hospital_locations"),
            params={"id": f"eq.{location_id}", "user_id": f"eq.{owner_user_id}"},
            extra_headers={"Prefer": "return=representation"},
            json_body={**payload, "updated_at": _iso(_utc_now())},
        )
        rows = resp.json() if resp.status_code == 200 else []
        if not rows:
            return None
        enriched = await self._enrich_supabase_hospitals(owner_user_id, [rows[0]])
        return enriched[0]

    async def update_hospital_geofence_state(
        self, owner_user_id: str, location_id: str, patch: dict[str, Any]
    ) -> None:
        await self._request(
            "PATCH",
            self._rest("hospital_locations"),
            params={"id": f"eq.{location_id}", "user_id": f"eq.{owner_user_id}"},
            json_body={**patch, "updated_at": _iso(_utc_now())},
        )

    async def delete_hospital_location(self, owner_user_id: str, location_id: str) -> bool:
        resp = await self._request(
            "DELETE",
            self._rest("hospital_locations"),
            params={"id": f"eq.{location_id}", "user_id": f"eq.{owner_user_id}"},
            extra_headers={"Prefer": "return=representation"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return len(rows) > 0

    async def get_location_settings(self, owner_user_id: str) -> dict[str, Any]:
        resp = await self._request(
            "GET",
            self._rest("location_reminder_settings"),
            params={"user_id": f"eq.{owner_user_id}"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        row = rows[0] if rows else {
            "user_id": owner_user_id,
            "location_reminders_enabled": False,
            "consent_granted_at": None,
            "consent_revoked_at": None,
            "cooldown_minutes": 180,
            "notify_on_arrival": True,
            "notify_doctor_brief": True,
            "notify_upcoming_appointment": True,
        }
        subs = await self.list_active_push_subscriptions(owner_user_id)
        return {**row, "has_active_push_subscription": len(subs) > 0}

    async def upsert_location_settings(self, owner_user_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        cur = await self.get_location_settings(owner_user_id)
        cur.pop("has_active_push_subscription", None)
        body = {**cur, **patch, "user_id": owner_user_id, "updated_at": _iso(_utc_now())}
        await self._request(
            "POST",
            self._rest("location_reminder_settings"),
            extra_headers={"Prefer": "resolution=merge-duplicates"},
            json_body=body,
        )
        return await self.get_location_settings(owner_user_id)

    async def upsert_push_subscription(
        self, owner_user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            self._rest("push_subscriptions"),
            extra_headers={"Prefer": "resolution=merge-duplicates,return=representation"},
            json_body={"user_id": owner_user_id, "active": True, "updated_at": _iso(_utc_now()), **payload},
        )
        if resp.status_code == 409:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Subscription endpoint cannot be reassigned across accounts.",
            )
        resp.raise_for_status()
        return resp.json()[0]

    async def deactivate_push_subscription(self, owner_user_id: str, endpoint: str) -> bool:
        resp = await self._request(
            "PATCH",
            self._rest("push_subscriptions"),
            params={"user_id": f"eq.{owner_user_id}", "endpoint": f"eq.{endpoint}"},
            extra_headers={"Prefer": "return=representation"},
            json_body={"active": False, "updated_at": _iso(_utc_now())},
        )
        rows = resp.json() if resp.status_code == 200 else []
        return len(rows) > 0

    async def list_active_push_subscriptions(self, owner_user_id: str) -> list[dict[str, Any]]:
        resp = await self._request(
            "GET",
            self._rest("push_subscriptions"),
            params={"user_id": f"eq.{owner_user_id}", "active": "eq.true"},
        )
        return resp.json() if resp.status_code == 200 else []

    async def create_location_event(self, owner_user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            self._rest("location_notification_events"),
            extra_headers={"Prefer": "return=representation"},
            json_body={"user_id": owner_user_id, **payload},
        )
        resp.raise_for_status()
        row = resp.json()[0]
        hosp = await self.get_hospital_location(owner_user_id, payload["hospital_location_id"])
        return {**row, "hospital_name": hosp["hospital_name"] if hosp else None}

    async def list_location_events(
        self, owner_user_id: str, limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]:
        resp = await self._request(
            "GET",
            self._rest("location_notification_events"),
            params={
                "user_id": f"eq.{owner_user_id}",
                "order": "created_at.desc",
                "limit": str(limit),
                "offset": str(offset),
            },
            extra_headers={"Prefer": "count=exact"},
        )
        rows = resp.json() if resp.status_code == 200 else []
        total = int(resp.headers.get("Content-Range", "0/0").split("/")[-1])
        hospitals = {h["id"]: h["hospital_name"] for h in await self.list_hospital_locations(owner_user_id)}
        return [{**r, "hospital_name": hospitals.get(r["hospital_location_id"])} for r in rows], total

    async def has_approved_doctor_brief(self, owner_user_id: str) -> bool:
        resp = await self._request(
            "GET",
            self._rest("doctor_briefs"),
            params={"user_id": f"eq.{owner_user_id}", "status": "eq.approved", "select": "id", "limit": "1"},
        )
        return bool(resp.status_code == 200 and resp.json())
