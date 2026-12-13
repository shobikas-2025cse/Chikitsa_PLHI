"""Gemini-independent, opt-in confirmation test using synthetic data only."""
from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / "backend" / ".env", override=False)

from backend.integration_tests.health_apis_supabase_live import _access_token, _profile_is_empty
from backend.main import app
from backend.supabase_client import get_supabase_client, get_user_scoped_supabase_client

_CATEGORIES = {
    "authentication_or_authorization",
    "document_not_found_or_not_owned",
    "validation_or_rpc_rejected",
    "timeout",
    "rate_limit",
    "server_error",
    "integration_check_failed",
    "database_cleanup_failed",
    "artifact_scope_mismatch",
    "cleanup_unexpected_error",
    "unexpected_error",
}


class HarnessFailure(RuntimeError):
    def __init__(self, category: str) -> None:
        self.category = category if category in _CATEGORIES else "unexpected_error"
        super().__init__(self.category)


def _category_for_status(status_code: int) -> str:
    if 200 <= status_code < 300:
        return "none"
    if status_code in {401, 403}:
        return "authentication_or_authorization"
    if status_code == 404:
        return "document_not_found_or_not_owned"
    if status_code in {408, 504}:
        return "timeout"
    if status_code == 422:
        return "validation_or_rpc_rejected"
    if status_code == 429:
        return "rate_limit"
    if 500 <= status_code < 600:
        return "server_error"
    return "unknown"


def report_confirmation_response(response) -> tuple[int | None, str]:
    raw_status = getattr(response, "status_code", None)
    status = raw_status if type(raw_status) is int and 100 <= raw_status <= 599 else None
    category = _category_for_status(status) if status is not None else "unknown"
    print(f"Confirmation HTTP status: {status if status is not None else 'unavailable'}")
    print(f"Confirmation error category: {category}")
    return status, category


def pending_document_payload(*, profile_id: str, document_id: str, file_name: str) -> dict:
    return {
        "id": document_id,
        "profile_id": profile_id,
        "document_type": "lab_report",
        "file_name": file_name,
        "storage_path": None,
        "report_date": None,
        "extraction_status": "pending_confirmation",
        "extracted_data": {
            "extraction_status": "completed",
            "verification_status": "pending_user_confirmation",
        },
    }


def synthetic_confirmed_records() -> list[dict]:
    return [{
        "test_name": "Synthetic Integration Result",
        "value": 12.5,
        "unit": "synthetic-unit",
        "reference_min": None,
        "reference_max": None,
        "status": "synthetic",
    }]


def _check(label: str, condition: bool) -> None:
    if not condition:
        raise HarnessFailure("integration_check_failed") from None
    print(f"PASS: {label}")


def _report_failure(exc: Exception) -> str:
    category = _failure_category(exc)
    status = "incomplete" if category in {
        "database_cleanup_failed", "artifact_scope_mismatch", "cleanup_unexpected_error"
    } else "stopped"
    print(f"FAIL: status={status} category={category}", file=sys.stderr)
    return category


def post_confirmation(api, *, document_id: str, token: str, records: list[dict]):
    try:
        return api.post(
            f"/api/v1/documents/{document_id}/confirm",
            headers={"Authorization": f"Bearer {token}"},
            json={"records": records},
        )
    except Exception as exc:
        raise HarnessFailure(_failure_category(exc)) from None


def verify_user_b_isolation(client, document_id: str) -> None:
    documents = client.table("medical_documents").select("id").eq("id", document_id).execute().data or []
    records = client.table("health_records").select("id").eq("document_id", document_id).execute().data or []
    _check("User B cannot read User A document metadata", not documents)
    _check("User B cannot read User A health records", not records)


def cleanup_confirmation_artifacts(
    client, *, user_id: str, profile_id: str, profile_name: str,
    document_id: str, file_name: str,
) -> bool:
    """Delete only the generated profile, document, and its generated records.

    This harness creates no Storage object. Every query is scoped to generated IDs
    and markers; a failed step aborts later destructive operations.
    """
    try:
        result = client.table("medical_documents").select(
            "id,profile_id,file_name,storage_path"
        ).eq("profile_id", profile_id).eq("file_name", file_name).execute()
    except Exception:
        raise HarnessFailure("database_cleanup_failed") from None
    rows = result.data or []
    for row in rows:
        if (str(row.get("id")) != document_id
                or str(row.get("profile_id")) != profile_id
                or row.get("file_name") != file_name
                or row.get("storage_path") is not None):
            raise HarnessFailure("artifact_scope_mismatch") from None

    for row in rows:
        try:
            client.table("health_records").delete().eq("document_id", document_id).execute()
            remaining_records = client.table("health_records").select("id").eq(
                "document_id", document_id
            ).execute().data or []
            if remaining_records:
                raise HarnessFailure("database_cleanup_failed") from None
            client.table("medical_documents").delete().eq("id", document_id).eq(
                "profile_id", profile_id
            ).eq("file_name", file_name).execute()
            remaining_documents = client.table("medical_documents").select("id").eq(
                "profile_id", profile_id
            ).eq("file_name", file_name).execute().data or []
            if remaining_documents:
                raise HarnessFailure("database_cleanup_failed") from None
        except HarnessFailure:
            raise
        except Exception:
            raise HarnessFailure("database_cleanup_failed") from None

    try:
        profile_result = client.table("health_profiles").select("id,user_id,full_name").eq(
            "id", profile_id
        ).eq("user_id", user_id).eq("full_name", profile_name).execute()
        profiles = profile_result.data or []
        if any(
            str(row.get("id")) != profile_id
            or str(row.get("user_id")) != user_id
            or row.get("full_name") != profile_name
            for row in profiles
        ):
            raise HarnessFailure("artifact_scope_mismatch") from None
        if profiles:
            client.table("health_profiles").delete().eq("id", profile_id).eq(
                "user_id", user_id
            ).eq("full_name", profile_name).execute()
            remaining_profiles = client.table("health_profiles").select("id").eq(
                "id", profile_id
            ).eq("user_id", user_id).eq("full_name", profile_name).execute().data or []
            if remaining_profiles:
                raise HarnessFailure("database_cleanup_failed") from None
    except HarnessFailure:
        raise
    except Exception:
        raise HarnessFailure("database_cleanup_failed") from None
    return True


def _failure_category(exc: Exception) -> str:
    if isinstance(exc, HarnessFailure):
        return exc.category
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "unexpected_error"


def run() -> None:
    tokens = {label: _access_token(label) for label in ("A", "B")}
    auth = get_supabase_client().auth
    users = {label: auth.get_user(token).user for label, token in tokens.items()}
    user_ids = {label: str(user.id) for label, user in users.items()}
    _check("configured accounts are distinct", user_ids["A"] != user_ids["B"])
    clients = {label: get_user_scoped_supabase_client(token) for label, token in tokens.items()}
    _check("User A has no existing health profile", _profile_is_empty(clients["A"], user_ids["A"]))
    _check("User B has no existing health profile", _profile_is_empty(clients["B"], user_ids["B"]))

    run_id = uuid4()
    profile_id = str(uuid4())
    document_id = str(uuid4())
    file_name = f"synthetic-confirmation-{run_id}.json"
    profile_name = f"Synthetic Confirmation User {run_id}"
    profile_attempted = False
    cleanup_failed = False
    try:
        profile_attempted = True
        clients["A"].table("health_profiles").insert({
            "id": profile_id,
            "user_id": user_ids["A"],
            "full_name": profile_name,
            "date_of_birth": "2000-01-01",
            "gender": "unspecified",
        }).execute()
        _check("created generated User A profile", True)

        document = pending_document_payload(
            profile_id=profile_id, document_id=document_id, file_name=file_name,
        )
        clients["A"].table("medical_documents").insert(document).execute()
        _check("created pending synthetic document metadata", True)

        records = synthetic_confirmed_records()
        with TestClient(app) as api:
            response = post_confirmation(
                api, document_id=document_id, token=tokens["A"], records=records,
            )
            status_code, _ = report_confirmation_response(response)
            _check("User A confirmation API succeeds", status_code == 200)
            try:
                result = response.json()
            except Exception:
                result = {}
            _check(
                "confirmation response reports confirmed",
                isinstance(result, dict)
                and result.get("status") == "confirmed"
                and result.get("records_inserted") == len(records),
            )

        saved = clients["A"].table("health_records").select(
            "id,document_id,test_name,value,unit,verified"
        ).eq("document_id", document_id).execute().data or []
        _check(
            "User A can read one server-verified health record",
            len(saved) == len(records)
            and all(
                row.get("verified") is True
                and str(row.get("document_id")) == document_id
                and row.get("test_name") == records[0]["test_name"]
                and float(row.get("value")) == records[0]["value"]
                and row.get("unit") == records[0]["unit"]
                for row in saved
            ),
        )
        document_state = clients["A"].table("medical_documents").select(
            "extraction_status,extracted_data"
        ).eq("id", document_id).eq("profile_id", profile_id).single().execute().data
        _check(
            "document and extraction verification statuses are confirmed",
            document_state.get("extraction_status") == "confirmed"
            and (document_state.get("extracted_data") or {}).get("verification_status") == "confirmed",
        )
        verify_user_b_isolation(clients["B"], document_id)
    except Exception as exc:
        raise HarnessFailure(_failure_category(exc)) from None
    finally:
        if profile_attempted:
            try:
                cleanup_confirmation_artifacts(
                    clients["A"], user_id=user_ids["A"], profile_id=profile_id,
                    profile_name=profile_name, document_id=document_id, file_name=file_name,
                )
                print("PASS: exact generated confirmation artifacts cleaned")
            except HarnessFailure as exc:
                cleanup_failed = True
                cleanup_category = exc.category
            except Exception:
                cleanup_failed = True
                cleanup_category = "cleanup_unexpected_error"
            if cleanup_failed:
                raise HarnessFailure(cleanup_category) from None


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        _report_failure(exc)
        raise SystemExit(1) from None
