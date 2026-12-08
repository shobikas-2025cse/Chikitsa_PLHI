"""India DPDP Act 2023 consent, data export, withdrawal, and account deletion routes."""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Request, status

from backend.config import Settings, get_settings
from backend.dependencies import get_store
from backend.schemas.privacy import (
    AccountDeleteRequest,
    AccountDeleteResponse,
    ConsentGrantRequest,
    ConsentRecordResponse,
    DataExportResponse,
    WithdrawConsentRequest,
)
from backend.security import AuthenticatedUser, client_ip_key, get_current_user, rate_limiter
from backend.services.audit import record_audit_event
from backend.services.store import DataStore

router = APIRouter(prefix="/api/v1/privacy", tags=["privacy"])


def _hash_optional(value: str | None) -> str | None:
    if not value:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


@router.post("/consent", response_model=ConsentRecordResponse, status_code=status.HTTP_201_CREATED)
async def grant_consent(
    body: ConsentGrantRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> ConsentRecordResponse:
    """Record explicit versioned user consent."""
    rate_limiter.check(
        f"consent:{current_user.user_id}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    row = await store.record_consent(
        current_user.user_id,
        {
            "consent_type": body.consent_type,
            "consent_version": body.consent_version,
            "privacy_policy_version": body.privacy_policy_version,
            "terms_version": body.terms_version,
            "granted": body.granted,
            "purpose": body.purpose,
            "ai_provider_disclosed": body.ai_provider_disclosed,
            "ip_hash": _hash_optional(client_ip_key(request)),
            "user_agent_hash": _hash_optional(request.headers.get("user-agent")),
        },
    )
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="privacy.consent_record",
        resource_type="consent_record",
        resource_id=row["id"],
        metadata={"consent_type": body.consent_type, "consent_version": body.consent_version},
    )
    return ConsentRecordResponse(**row)


@router.get("/consent", response_model=list[ConsentRecordResponse])
async def list_consents(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> list[ConsentRecordResponse]:
    """List user's versioned consent history."""
    rows = await store.list_consents(current_user.user_id)
    return [ConsentRecordResponse(**r) for r in rows]


@router.post("/withdraw-consent")
async def withdraw_consent(
    body: WithdrawConsentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> dict[str, int | str]:
    """Withdraw previously granted consent for a specific processing category."""
    updated = await store.withdraw_consent(current_user.user_id, body.consent_type)
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="privacy.consent_withdraw",
        resource_type="consent_record",
        metadata={"consent_type": body.consent_type, "withdrawn_count": updated},
    )
    return {"consent_type": body.consent_type, "withdrawn_count": updated}


@router.get("/export", response_model=DataExportResponse)
async def export_my_data(
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> DataExportResponse:
    """Export all user records stored by Chikitsa in JSON format."""
    rate_limiter.check(
        f"export:{current_user.user_id}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    data = await store.export_user_data(current_user.user_id)
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="privacy.data_export",
        resource_type="account",
        resource_id=current_user.user_id,
    )
    return DataExportResponse(**data)


@router.delete("/account", response_model=AccountDeleteResponse)
async def delete_my_account(
    _body: AccountDeleteRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> AccountDeleteResponse:
    """Permanently delete user database records, stored files, and auth identity."""
    rate_limiter.check(
        f"delete_acct:{current_user.user_id}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    removed_files, counts = await store.delete_user_account(current_user.user_id)
    await record_audit_event(
        store,
        user_id=None,
        action="privacy.account_delete",
        resource_type="account",
        metadata={"storage_objects_removed": removed_files},
    )
    return AccountDeleteResponse(
        deleted=True,
        storage_objects_removed=removed_files,
        records_removed=counts,
    )
