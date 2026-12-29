"""Opt-in two-user integration test for document persistence. Uses only synthetic data."""
from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi.testclient import TestClient
import pymupdf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / "backend" / ".env", override=False)

from backend.integration_tests.health_apis_supabase_live import _access_token, _profile_is_empty
from backend.main import app
from backend.supabase_client import get_supabase_client, get_user_scoped_supabase_client

_ERROR_CATEGORIES = {
    "authentication_or_authorization",
    "timeout",
    "rate_limit",
    "request_rejected",
    "service_error",
    "unknown",
    "integration_check_failed",
    "storage_cleanup_failed",
    "database_cleanup_failed",
    "artifact_scope_mismatch",
    "cleanup_unexpected_error",
    "unexpected_error",
    "confirmation_succeeded",
    "document_not_found_or_not_owned",
    "validation_or_rpc_rejected",
    "server_error",
}

_RPC_SQLSTATE_CATEGORIES = {
    "P0001": "business_rule_rejected",
    "P0002": "document_not_found_or_not_owned",
    "22023": "validation_or_state_rejected",
    "28000": "authentication_required",
    "42501": "permission_denied",
}


class HarnessFailure(RuntimeError):
    """Failure containing only a fixed, allowlisted diagnostic category."""

    def __init__(self, category: str) -> None:
        self.category = category if category in _ERROR_CATEGORIES else "unknown"
        super().__init__(self.category)


def _failure_category(exc: Exception) -> str:
    if isinstance(exc, HarnessFailure):
        return exc.category
    if isinstance(exc, AssertionError):
        return "integration_check_failed"
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "unexpected_error"


def _report_failure(exc: Exception, *, file=None) -> str:
    category = _failure_category(exc)
    status = "incomplete" if category in {
        "storage_cleanup_failed", "database_cleanup_failed", "artifact_scope_mismatch",
        "cleanup_unexpected_error",
    } else "stopped"
    print(f"FAIL: status={status} category={category}", file=file or sys.stderr)
    return category


def check(label: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(label)
    print(f"PASS: {label}")


def _upload_error_category(status_code: int) -> str:
    """Map HTTP status to a fixed diagnostic label without reading response data."""
    if 200 <= status_code < 300:
        return "none"
    if status_code in {401, 403}:
        return "authentication_or_authorization"
    if status_code in {408, 504}:
        return "timeout"
    if status_code == 429:
        return "rate_limit"
    if 400 <= status_code < 500:
        return "request_rejected"
    if 500 <= status_code < 600:
        return "service_error"
    return "unknown"


def _confirmation_error_category(status_code: int) -> str:
    if 200 <= status_code < 300:
        return "confirmation_succeeded"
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


def _report_confirmation_response(response, *, rpc_sqlstate: str | None = None) -> None:
    raw_status = getattr(response, "status_code", None)
    status_code = raw_status if type(raw_status) is int and 100 <= raw_status <= 599 else None
    category = _confirmation_error_category(status_code) if status_code is not None else "unknown"
    print(f"Confirmation HTTP status: {status_code if status_code is not None else 'unavailable'}")
    print(f"Confirmation error category: {category}")
    if rpc_sqlstate is not None:
        rpc_category = _RPC_SQLSTATE_CATEGORIES.get(rpc_sqlstate)
        if rpc_category is None:
            print("Confirmation RPC diagnostic category: unknown")
        else:
            print(f"Confirmation RPC SQLSTATE: {rpc_sqlstate}")
            print(f"Confirmation RPC error category: {rpc_category}")


def _post_confirmation(api, *, document_id: str, authorization: str, records: list[dict]):
    try:
        return api.post(
            f"/api/v1/documents/{document_id}/confirm",
            headers={"Authorization": authorization}, json={"records": records},
        )
    except Exception as exc:
        raise HarnessFailure(_failure_category(exc)) from None


def _report_upload_response(response) -> tuple[dict, str | None, str | None]:
    try:
        body = response.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    document_id = body.get("document_id") if isinstance(body.get("document_id"), str) else None
    storage_path = body.get("storage_path") if isinstance(body.get("storage_path"), str) else None
    print(f"Upload/extraction HTTP status: {response.status_code}")
    print(
        "Artifact identifiers captured: "
        f"document_id={'yes' if document_id else 'no'}, "
        f"storage_path={'yes' if storage_path else 'no'}"
    )
    print(f"Upload/extraction error category: {_upload_error_category(response.status_code)}")
    return body, document_id, storage_path


def cleanup_test_artifacts(
    client, *, user_id: str, profile_id: str, document_id: str,
    file_name: str, expected_storage_path: str,
) -> list[str]:
    """Recover/delete this run's artifacts only, retaining DB pointers on failures."""
    canonical_path = f"{user_id}/{document_id}.pdf"
    if expected_storage_path != canonical_path:
        raise HarnessFailure("artifact_scope_mismatch") from None
    try:
        result = client.table("medical_documents").select(
            "id,profile_id,file_name,storage_path"
        ).eq("profile_id", profile_id).eq("file_name", file_name).execute()
    except Exception:
        raise HarnessFailure("database_cleanup_failed") from None
    rows = result.data or []
    ids = []
    paths = {expected_storage_path}
    for row in rows:
        if (str(row.get("profile_id")) != profile_id
                or row.get("file_name") != file_name
                or str(row.get("id")) != document_id
                or row.get("storage_path") != canonical_path):
            raise HarnessFailure("artifact_scope_mismatch") from None
        ids.append(str(row["id"]))
        paths.add(row["storage_path"])

    # Do not delete metadata/profile if object removal fails; retain the row as
    # a precise recovery pointer for the operator.
    try:
        client.storage.from_("medical-documents").remove(sorted(paths))
    except Exception:
        raise HarnessFailure("storage_cleanup_failed") from None

    for row_id in ids:
        try:
            client.table("health_records").delete().eq("document_id", row_id).execute()
            client.table("medical_documents").delete().eq("id", row_id).eq(
                "profile_id", profile_id
            ).eq("file_name", file_name).execute()
        except Exception:
            raise HarnessFailure("database_cleanup_failed") from None
    try:
        client.table("health_profiles").delete().eq("id", profile_id).eq(
            "user_id", user_id
        ).execute()
    except Exception:
        raise HarnessFailure("database_cleanup_failed") from None
    return ids


def make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Synthetic laboratory report\nGlucose 91 mg/dL\nReference interval 70 to 99 mg/dL")
    return doc.tobytes()


def run() -> None:
    tokens = {name: _access_token(name) for name in ("A", "B")}
    auth = get_supabase_client().auth
    users = {name: auth.get_user(token).user for name, token in tokens.items()}
    user_ids = {name: str(user.id) for name, user in users.items()}
    check("configured accounts are distinct", user_ids["A"] != user_ids["B"])
    clients = {name: get_user_scoped_supabase_client(token) for name, token in tokens.items()}
    # Preflight both accounts before the first write; do not inspect any existing rows.
    check("User A has no existing health profile", _profile_is_empty(clients["A"], user_ids["A"]))
    check("User B has no existing health profile", _profile_is_empty(clients["B"], user_ids["B"]))

    test_run_id = uuid4()
    profile_id = str(uuid4())
    document_id = str(test_run_id)
    file_name = f"synthetic-lab-report-{test_run_id}.pdf"
    storage_path = f"{user_ids['A']}/{document_id}.pdf"
    profile_attempted = False
    cleanup_errors: list[str] = []
    try:
        profile_attempted = True
        clients["A"].table("health_profiles").insert({
            "id": profile_id, "user_id": user_ids["A"],
            "full_name": "Synthetic Integration User A", "date_of_birth": "2000-01-01",
            "gender": "unspecified",
        }).execute()
        print("PASS: created User A synthetic profile")

        headers = {name: {"Authorization": f"Bearer {token}"} for name, token in tokens.items()}
        pdf_bytes = make_pdf()
        with TestClient(app) as api:
            response = api.post(
                "/api/v1/documents",
                headers=headers["A"],
                data={"profile_id": profile_id, "document_id": document_id, "document_type": "lab_report"},
                files={"file": (file_name, pdf_bytes, "application/pdf")},
            )
            body, response_document_id, response_storage_path = _report_upload_response(response)
            if response_document_id and response_document_id != document_id:
                raise RuntimeError("Response document ID differs from this run's generated ID")
            if response_storage_path and response_storage_path != storage_path:
                raise RuntimeError("Response Storage path differs from this run's generated path")
            check("synthetic PDF upload and extraction succeed", response.status_code == 201)
            document_id = document_id or body["document_id"]
            storage_path = storage_path or body["storage_path"]
            check("Storage path is scoped to User A", storage_path.startswith(f"{user_ids['A']}/"))
            check("extraction is pending user confirmation", body["extraction"]["verification_status"] == "pending_user_confirmation")
            meta = clients["A"].table("medical_documents").select("id,profile_id,storage_path,extraction_status,extracted_data").eq("id", document_id).single().execute().data
            check("metadata and extraction persisted in review-ready state", meta["profile_id"] == profile_id and meta["storage_path"] == storage_path and meta["extraction_status"] == "pending_confirmation" and meta["extracted_data"]["verification_status"] == "pending_user_confirmation")
            pdf_from_storage = clients["A"].storage.from_("medical-documents").download(storage_path)
            check("User A can download own synthetic PDF", pdf_from_storage == pdf_bytes)

            extracted = body["extraction"]["extracted_fields"]["lab_results"]
            records = []
            for item in extracted:
                name = item.get("parameter") or item.get("test_name")
                raw = item.get("result_value")
                try:
                    value = float(raw) if raw is not None else None
                except (TypeError, ValueError):
                    continue
                if name and value is not None:
                    records.append({"test_name": name, "value": value, "unit": item.get("unit"), "reference_min": None, "reference_max": None, "status": None})
            check("Gemini returned at least one numeric synthetic lab result", bool(records))
            confirmed = _post_confirmation(
                api, document_id=document_id,
                authorization=headers["A"]["Authorization"], records=records,
            )
            _report_confirmation_response(confirmed)
            check("explicit confirmation succeeds", confirmed.status_code == 200)
            result = confirmed.json()
            check("RPC reports confirmed records", result.get("status") == "confirmed" and result.get("records_inserted") == len(records))
            saved = clients["A"].table("health_records").select("id,verified").eq("document_id", document_id).execute().data
            check("all persisted records are verified", len(saved) == len(records) and all(row["verified"] is True for row in saved))
            repeat = api.post(f"/api/v1/documents/{document_id}/confirm", headers=headers["A"], json={"records": records})
            check("repeated confirmation is idempotent", repeat.status_code == 200 and repeat.json().get("status") == "already_confirmed" and repeat.json().get("records_inserted") == 0)
            count_after_repeat = clients["A"].table("health_records").select("id", count="exact").eq("document_id", document_id).execute()
            check("retry created no duplicate health records", count_after_repeat.count == len(records))
            final_doc = clients["A"].table("medical_documents").select("extraction_status,extracted_data").eq("id", document_id).single().execute().data
            check("document and extraction verification statuses are confirmed", final_doc["extraction_status"] == "confirmed" and final_doc["extracted_data"]["verification_status"] == "confirmed")

            cross_read = clients["B"].table("medical_documents").select("id").eq("id", document_id).execute().data
            check("User B cannot read User A document metadata", not cross_read)
            denied_confirm = api.post(f"/api/v1/documents/{document_id}/confirm", headers=headers["B"], json={"records": records})
            check("User B cannot confirm User A document", denied_confirm.status_code == 404)
            try:
                clients["B"].storage.from_("medical-documents").download(storage_path)
                storage_denied = False
            except Exception:
                storage_denied = True
            check("User B cannot download User A PDF", storage_denied)
            print("PASS: integration checks completed; cleanup begins")
    except Exception as exc:
        raise HarnessFailure(_failure_category(exc)) from None
    finally:
        # Only delete artifacts whose IDs were returned/generated by this run.
        if profile_attempted:
            try:
                recovered = cleanup_test_artifacts(
                    clients["A"], user_id=user_ids["A"], profile_id=profile_id,
                    document_id=document_id, file_name=file_name,
                    expected_storage_path=storage_path,
                )
                print(f"PASS: cleaned this run's Storage object and {len(recovered)} recovered document rows")
                print("PASS: removed this run's User A profile")
            except HarnessFailure as exc:
                cleanup_errors.append(exc.category)
            except Exception:
                cleanup_errors.append("cleanup_unexpected_error")
        if cleanup_errors:
            raise HarnessFailure(cleanup_errors[0]) from None
        if profile_attempted and not cleanup_errors:
            print("PASS: cleanup complete; no Auth users were created or deleted")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        _report_failure(exc)
        raise SystemExit(1) from None
