from types import SimpleNamespace
from datetime import date
from uuid import UUID, uuid4
import httpx
import pytest
from fastapi.testclient import TestClient
from backend.services import document_persistence_service as persistence
from backend import supabase_client
from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app
from backend.routes.documents import _extracted_report_date
from backend.schemas.documents import (
    ConfirmDocumentRequest, ConfirmDocumentResponse, StructuredExtractionData,
)
from backend.integration_tests.document_persistence_supabase_live import (
    HarnessFailure,
    _post_confirmation,
    _report_confirmation_response,
    _report_failure,
    _report_upload_response,
    cleanup_test_artifacts,
)


def test_extracted_lab_report_date_is_available_for_document_metadata():
    extraction = SimpleNamespace(
        document_type="lab_report",
        extracted_fields=SimpleNamespace(lab_results=[
            SimpleNamespace(report_date="2025-08-14"),
            SimpleNamespace(report_date="2025-08-14"),
        ]),
    )
    assert _extracted_report_date(extraction) == "2025-08-14"


def test_extracted_report_date_normalizes_supported_format_and_rejects_ambiguity():
    for values, expected in (
        (["15/11/2026", "15-11-2026"], "2026-11-15"),
        (["November 15, 2026", None], "2026-11-15"),
        (["2026-11-15", "2026-11-16"], None),
        (["31/02/2026"], None),
    ):
        extraction = SimpleNamespace(
            document_type="lab_report",
            extracted_fields=SimpleNamespace(
                lab_results=[SimpleNamespace(report_date=value) for value in values]
            ),
        )
        assert _extracted_report_date(extraction) == expected


def test_missing_conflicting_or_invalid_extracted_report_dates_stay_missing():
    for values in ([], ["not-a-date"], ["2025-08-14", "2025-08-15"]):
        extraction = SimpleNamespace(
            document_type="lab_report",
            extracted_fields=SimpleNamespace(
                lab_results=[SimpleNamespace(report_date=value) for value in values]
            ),
        )
        assert _extracted_report_date(extraction) is None


def test_persisted_document_upload_accepts_pdf_and_supported_images():
    assert persistence.validate_document(b"%PDF-1.7 test", "application/pdf", "report.pdf") == (
        "application/pdf", ".pdf"
    )
    assert persistence.validate_document(b"\xff\xd8\xff\xe0test", "image/jpeg", "scan.jpg") == (
        "image/jpeg", ".jpg"
    )
    assert persistence.validate_document(b"\xff\xd8\xff\xe0test", "image/jpeg", "scan.jpeg") == (
        "image/jpeg", ".jpeg"
    )
    assert persistence.validate_document(b"\x89PNG\r\n\x1a\nimage", "image/png", "scan.png") == (
        "image/png", ".png"
    )
    for data, mime, filename in (
        (b"RIFFxxxxWEBP", "image/webp", "scan.webp"),
        (b"\x89PNG\r\n\x1a\nimage", "image/jpeg", "scan.jpg"),
        (b"%PDF-1.7 test", "application/pdf", "report.png"),
        (b"%PDF-1.7 test", "image/png", "report.pdf"),
    ):
        with pytest.raises(ValueError):
            persistence.validate_document(data, mime, filename)


class _DocumentQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.update_payload = None

    def select(self, *_args):
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def update(self, payload):
        self.update_payload = payload
        return self

    def limit(self, _count):
        return self

    def execute(self):
        rows = self.rows
        for key, value in self.filters:
            rows = [row for row in rows if str(row.get(key)) == str(value)]
        if self.update_payload is not None:
            for row in rows:
                row.update(self.update_payload)
        return SimpleNamespace(data=rows)


class _ConfirmationValidationClient:
    def __init__(self, document, owner="user-a"):
        self.documents = [document]
        self.profiles = [{"id": document["profile_id"], "user_id": owner}]

    def table(self, name):
        return _DocumentQuery({"medical_documents": self.documents, "health_profiles": self.profiles}[name])


def test_confirmation_payload_must_match_owned_persisted_lab_extraction():
    profile_id, document_id = uuid4(), uuid4()
    document = {
        "id": str(document_id), "profile_id": str(profile_id), "document_type": "lab_report",
        "extraction_status": "pending_confirmation", "extracted_data": {
            "extracted_fields": {"lab_results": [{
                "parameter": "Glucose", "result_value": "90", "unit": "mg/dL",
            }]}
        },
    }
    client = _ConfirmationValidationClient(document)
    record = {"test_name": "Glucose", "value": 90.0, "unit": "mg/dL", "reference_min": None, "reference_max": None, "status": None}
    persistence.validate_confirmation_matches_extraction(
        client, user_id="user-a", document_id=document_id, records=[record]
    )
    with pytest.raises(ValueError, match="match the persisted extraction"):
        persistence.validate_confirmation_matches_extraction(
            client, user_id="user-a", document_id=document_id,
            records=[{**record, "value": 91.0}],
        )
    with pytest.raises(LookupError):
        persistence.validate_confirmation_matches_extraction(
            _ConfirmationValidationClient(document, owner="other-user"),
            user_id="user-a", document_id=document_id, records=[record],
        )


def test_confirmation_rejects_prescriptions_and_non_numeric_extraction():
    document_id, profile_id = uuid4(), uuid4()
    document = {
        "id": str(document_id), "profile_id": str(profile_id), "document_type": "prescription",
        "extraction_status": "pending_confirmation", "extracted_data": {},
    }
    with pytest.raises(ValueError, match="Only pending laboratory"):
        persistence.validate_confirmation_matches_extraction(
            _ConfirmationValidationClient(document), user_id="user-a",
            document_id=document_id, records=[],
        )
    document["document_type"] = "lab_report"
    document["extracted_data"] = {"extracted_fields": {"lab_results": [{
        "parameter": "Glucose", "result_value": "90 mg/dL",
    }]}}
    with pytest.raises(ValueError, match="not numeric"):
        persistence.validate_confirmation_matches_extraction(
            _ConfirmationValidationClient(document), user_id="user-a",
            document_id=document_id, records=[],
        )


@pytest.mark.parametrize("outer_status", ["pending_confirmation", "confirmed"])
def test_owner_can_explicitly_save_report_date_on_pending_or_confirmed_lab(outer_status):
    document_id, profile_id = uuid4(), uuid4()
    document = {
        "id": str(document_id), "profile_id": str(profile_id),
        "document_type": "lab_report", "extraction_status": outer_status,
        "report_date": None,
    }
    client = _ConfirmationValidationClient(document)
    result = persistence.save_document_report_date(
        client, document_id=document_id, user_id="user-a", report_date=date(2026, 11, 15),
    )
    assert result == {"report_date": "2026-11-15"}
    assert document["report_date"] == "2026-11-15"


def test_extraction_update_persists_normalized_report_date_with_json_extraction():
    document_id, profile_id = uuid4(), uuid4()
    document = {
        "id": str(document_id), "profile_id": str(profile_id),
        "document_type": "lab_report", "extraction_status": "pending",
        "report_date": None, "extracted_data": None,
    }
    extraction = {
        "filename": "fictional-lab.pdf",
        "document_type": "lab_report",
        "extraction_status": "completed",
        "verification_status": "pending_user_confirmation",
        "extracted_fields": {
            "lab_results": [{"report_date": "2026-11-15"}],
            "medications": [],
        },
    }
    persistence.update_document_extraction(
        _ConfirmationValidationClient(document),
        document_id=document_id,
        extraction=extraction,
        report_date="2026-11-15",
    )
    assert document["extraction_status"] == "pending_confirmation"
    assert document["report_date"] == "2026-11-15"
    assert document["extracted_data"] == extraction


def test_report_date_correction_requires_owned_lab_document_in_reviewable_state():
    document_id, profile_id = uuid4(), uuid4()
    document = {
        "id": str(document_id), "profile_id": str(profile_id),
        "document_type": "lab_report", "extraction_status": "confirmed",
    }
    with pytest.raises(LookupError):
        persistence.save_document_report_date(
            _ConfirmationValidationClient(document, owner="other-user"),
            document_id=document_id, user_id="user-a", report_date=date(2026, 11, 15),
        )
    document["document_type"] = "prescription"
    with pytest.raises(ValueError, match="laboratory reports"):
        persistence.save_document_report_date(
            _ConfirmationValidationClient(document),
            document_id=document_id, user_id="user-a", report_date=date(2026, 11, 15),
        )
    document["document_type"] = "lab_report"
    document["extraction_status"] = "pending"
    with pytest.raises(ValueError, match="reviewable or confirmed"):
        persistence.save_document_report_date(
            _ConfirmationValidationClient(document),
            document_id=document_id, user_id="user-a", report_date=date(2026, 11, 15),
        )


def test_report_date_endpoint_requires_auth_and_updates_only_owned_document(authenticated_client):
    document_id, profile_id = uuid4(), uuid4()
    document = {
        "id": str(document_id), "profile_id": str(profile_id),
        "document_type": "lab_report", "extraction_status": "confirmed",
        "report_date": None,
    }
    client = _ConfirmationValidationClient(document, owner="test-user-123")
    app.dependency_overrides[get_current_user_supabase_client] = lambda: client
    response = authenticated_client.post(
        f"/api/v1/documents/{document_id}/report-date",
        json={"report_date": "2026-11-15"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "document_id": str(document_id),
        "report_date": "2026-11-15",
    }
    assert document["report_date"] == "2026-11-15"

    app.dependency_overrides.pop(get_authenticated_user)
    unauthorized = TestClient(app).post(
        f"/api/v1/documents/{document_id}/report-date",
        json={"report_date": "2026-11-15"},
    )
    assert unauthorized.status_code == 401


class _RpcBuilder:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.name = None
        self.params = None

    def execute(self):
        if self.error:
            raise self.error
        return SimpleNamespace(data=self.response)


class _RpcClient:
    def __init__(self, response=None, error=None):
        self.builder = _RpcBuilder(response, error)

    def rpc(self, name, params):
        self.builder.name = name
        self.builder.params = params
        return self.builder


@pytest.mark.parametrize("operation", ["upload", "download", "remove"])
def test_storage_requests_carry_user_bearer_jwt(monkeypatch, operation):
    token = "opaque-test-jwt-do-not-print"
    captured = {}

    def handler(request):
        captured["authorization"] = request.headers.get("Authorization")
        if request.method == "GET":
            return httpx.Response(200, content=b"%PDF-test")
        if request.method == "DELETE":
            return httpx.Response(200, json=[{"name": "document.pdf"}])
        return httpx.Response(200, json={"Key": "medical-documents/user/doc.pdf"})

    transport_client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(supabase_client, "get_settings", lambda: SimpleNamespace(
        supabase_url="https://example.supabase.co", supabase_anon_key="anon-test"
    ))
    original_create = supabase_client.create_client

    def make_client(url, key, options):
        options.httpx_client = transport_client
        return original_create(url, key, options=options)

    monkeypatch.setattr(supabase_client, "create_client", make_client)
    client = supabase_client.get_user_scoped_supabase_client(token)
    bucket = client.storage.from_("medical-documents")
    if operation == "upload":
        bucket.upload("user/document.pdf", b"%PDF-test", {"content-type": "application/pdf", "upsert": "false"})
    elif operation == "download":
        bucket.download("user/document.pdf")
    else:
        bucket.remove(["user/document.pdf"])
    assert captured["authorization"] == f"Bearer {token}"
    transport_client.close()


def test_confirm_calls_rpc_with_document_and_confirmed_records():
    document_id = uuid4()
    client = _RpcClient({"status": "confirmed", "records_inserted": 1})
    result = persistence.confirm_document(client, document_id=document_id, records=[{"test_name": "Glucose", "value": 90}])
    assert result == {"status": "confirmed", "records_inserted": 1}
    assert client.builder.name == "confirm_medical_document"
    assert client.builder.params == {"p_document_id": str(document_id), "p_records": [{"test_name": "Glucose", "value": 90}]}


def test_confirm_already_confirmed_is_idempotent():
    class AlreadyConfirmed(Exception):
        code = "P0001"
    client = _RpcClient(error=AlreadyConfirmed("Document already confirmed"))
    result = persistence.confirm_document(client, document_id=uuid4(), records=[{"test_name": "A"}])
    assert result == {"status": "already_confirmed", "records_inserted": 0}


def test_confirm_maps_rpc_ownership_error_to_not_found():
    class NotOwned(Exception):
        code = "P0002"
    with pytest.raises(LookupError):
        persistence.confirm_document(_RpcClient(error=NotOwned()), document_id=uuid4(), records=[{"test_name": "A"}])


def test_confirm_maps_missing_rpc_to_blocked_persistence_error():
    with pytest.raises(persistence.PersistenceError, match="migration must be applied"):
        persistence.confirm_document(_RpcClient(error=RuntimeError("function missing")), document_id=uuid4(), records=[{"test_name": "A"}])


def test_prescription_confirmation_rpc_sends_document_id_only_and_returns_count():
    document_id = uuid4()
    client = _RpcClient({"status": "confirmed", "items_inserted": 2})
    result = persistence.confirm_prescription_document(client, document_id=document_id)
    assert result == {"status": "confirmed", "items_inserted": 2}
    assert client.builder.name == "confirm_prescription_document"
    assert client.builder.params == {"p_document_id": str(document_id)}


def test_prescription_confirmation_is_idempotent_and_hides_nonowned_document():
    document_id = uuid4()
    already = _RpcClient({"status": "already_confirmed", "items_inserted": 0})
    assert persistence.confirm_prescription_document(already, document_id=document_id) == {
        "status": "already_confirmed", "items_inserted": 0,
    }

    class NotOwned(Exception):
        code = "P0002"

    with pytest.raises(LookupError):
        persistence.confirm_prescription_document(_RpcClient(error=NotOwned()), document_id=document_id)


def test_prescription_confirmation_maps_rpc_already_confirmed_to_idempotent_success():
    class AlreadyConfirmed(Exception):
        code = "P0001"

    result = persistence.confirm_prescription_document(
        _RpcClient(error=AlreadyConfirmed("Prescription already confirmed")),
        document_id=uuid4(),
    )
    assert result == {"status": "already_confirmed", "items_inserted": 0}


def test_prescription_state_diagnostic_logs_only_allowlisted_state_and_shape(caplog):
    doc_id = uuid4()
    profile_id = uuid4()
    client = _ConfirmationValidationClient({
        "id": str(doc_id),
        "profile_id": str(profile_id),
        "document_type": "prescription",
        "extraction_status": "pending_confirmation",
        "extracted_data": {
            "document_type": "prescription",
            "extraction_status": "completed",
            "verification_status": "pending_user_confirmation",
            "extracted_fields": {"medications": [{"medicine_name": "PRIVATE_MEDICINE"}]},
        },
    })
    with caplog.at_level("WARNING"):
        persistence._log_prescription_state_diagnostic(
            client, doc_id, "outer_or_verification_status_mismatch",
        )
    logged = caplog.text
    assert "document_type=prescription" in logged
    assert "outer_status=pending_confirmation" in logged
    assert "nested_extraction_status=completed" in logged
    assert "verification_status=pending_user_confirmation" in logged
    assert "medications_shape=array medication_count=1" in logged
    assert "PRIVATE_MEDICINE" not in logged
    assert str(doc_id) not in logged and str(profile_id) not in logged


def test_prescription_rejection_rpc_is_idempotent_and_sends_no_extracted_values():
    document_id = uuid4()
    client = _RpcClient({"status": "rejected"})
    assert persistence.reject_prescription_document(client, document_id=document_id) == {"status": "rejected"}
    assert client.builder.name == "reject_prescription_document"
    assert client.builder.params == {"p_document_id": str(document_id)}

    repeated = _RpcClient({"status": "already_rejected"})
    assert persistence.reject_prescription_document(repeated, document_id=document_id) == {
        "status": "already_rejected",
    }


@pytest.mark.parametrize("action", [
    persistence.confirm_prescription_document,
    persistence.reject_prescription_document,
])
def test_prescription_action_maps_invalid_status_to_client_error(action):
    class InvalidState(Exception):
        code = "22023"

    with pytest.raises(ValueError, match="not in a valid state"):
        action(_RpcClient(error=InvalidState()), document_id=uuid4())


def test_extraction_verification_schema_accepts_rejected_and_confirmed_states():
    base = {
        "filename": "fictional.pdf", "document_type": "prescription",
        "extraction_status": "completed", "total_pages": 1,
        "ocr_required": False, "extracted_fields": {"medications": [], "lab_results": []},
    }
    for state in ("pending_user_confirmation", "confirmed", "rejected"):
        assert StructuredExtractionData(**base, verification_status=state).verification_status == state
    with pytest.raises(Exception):
        StructuredExtractionData(**base, verification_status="unknown")


def test_prescription_action_endpoints_are_authenticated_and_forward_only_document_id():
    class RouteRpcClient(_RpcClient):
        def __init__(self):
            super().__init__({"status": "confirmed", "items_inserted": 1})
            self.calls = []

        def rpc(self, name, params):
            self.calls.append((name, params))
            return super().rpc(name, params)

    document_id = uuid4()
    client = RouteRpcClient()
    app.dependency_overrides[get_authenticated_user] = lambda: {"id": "user-a"}
    app.dependency_overrides[get_current_user_supabase_client] = lambda: client
    try:
        response = TestClient(app).post(f"/api/v1/documents/{document_id}/prescription/confirm")
        assert response.status_code == 200
        assert response.json() == {
            "success": True, "document_id": str(document_id),
            "status": "confirmed", "items_inserted": 1,
        }
        assert client.calls == [("confirm_prescription_document", {"p_document_id": str(document_id)})]

        client.builder.response = {"status": "rejected"}
        rejected = TestClient(app).post(f"/api/v1/documents/{document_id}/prescription/reject")
        assert rejected.status_code == 200
        assert rejected.json() == {
            "success": True, "document_id": str(document_id), "status": "rejected",
        }
        assert client.calls[-1] == ("reject_prescription_document", {"p_document_id": str(document_id)})

        app.dependency_overrides.pop(get_authenticated_user)
        unauthorized = TestClient(app).post(f"/api/v1/documents/{document_id}/prescription/reject")
        assert unauthorized.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_confirmation_request_rejects_server_controlled_or_unknown_fields():
    with pytest.raises(Exception):
        ConfirmDocumentRequest(records=[{"test_name": "A", "verified": True}])
    with pytest.raises(Exception):
        ConfirmDocumentRequest(records=[{"test_name": "A", "unexpected": 1}])
    with pytest.raises(Exception):
        ConfirmDocumentRequest(records=[{"test_name": " ", "value": "not numeric"}])


def test_confirmation_request_rejects_more_than_500_records():
    with pytest.raises(Exception):
        ConfirmDocumentRequest(records=[{"test_name": "A"}] * 501)


def test_confirmation_response_contract_for_success_and_retry():
    document_id = uuid4()
    success = ConfirmDocumentResponse(document_id=document_id, status="confirmed", records_inserted=2)
    retry = ConfirmDocumentResponse(document_id=document_id, status="already_confirmed", records_inserted=0)
    assert success.records_inserted == 2
    assert retry.status == "already_confirmed" and retry.records_inserted == 0


@pytest.mark.parametrize("status", [201, 503])
def test_upload_diagnostics_capture_ids_without_logging_response_data(capsys, status):
    sensitive_values = [
        "Glucose", "91", "Metformin", "Synthetic evidence text", "Synthetic Person",
        "secret-test-api-key", "fake@example.test", "synthetic-document-id",
        "synthetic-user/synthetic-document.pdf",
    ]
    response = SimpleNamespace(
        status_code=status,
        json=lambda: {
            "document_id": "synthetic-document-id",
            "storage_path": "synthetic-user/synthetic-document.pdf",
            "detail": "Bearer abc.def.ghi; contact fake@example.test",
            "patient_name": "Synthetic Person",
            "extracted_fields": {
                "lab_results": [{
                    "test_name": "Glucose", "value": "91", "evidence_text": "Synthetic evidence text",
                }],
                "medications": [{"medicine_name": "Metformin"}],
            },
            "api_key": "secret-test-api-key",
        },
    )
    body, document_id, storage_path = _report_upload_response(response)
    output = capsys.readouterr().out
    assert document_id == body["document_id"]
    assert storage_path == body["storage_path"]
    assert f"HTTP status: {status}" in output
    assert "Artifact identifiers captured: document_id=yes, storage_path=yes" in output
    expected_category = "none" if status == 201 else "service_error"
    assert f"error category: {expected_category}" in output
    assert len(output.splitlines()) == 3
    assert all(value not in output for value in sensitive_values)
    if status == 503:
        _report_failure(AssertionError("Glucose 91 mg/dL user-a/doc-run.pdf secret-test-api-key"))
        failed_output = capsys.readouterr()
        assert failed_output.out == ""
        assert failed_output.err.strip() == "FAIL: status=stopped category=integration_check_failed"
        assert all(value not in failed_output.err for value in sensitive_values)


@pytest.mark.parametrize(
    ("status", "expected_category"),
    [(200, "confirmation_succeeded"), (404, "document_not_found_or_not_owned"),
     (422, "validation_or_rpc_rejected"), (503, "server_error")],
)
def test_confirmation_response_logs_only_status_and_fixed_category(capsys, status, expected_category):
    response = SimpleNamespace(
        status_code=status,
        json=lambda: (_ for _ in ()).throw(RuntimeError(
            "patient secret-test-api-key evidence text profile-run doc-run storage/path"
        )),
    )
    _report_confirmation_response(response)
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [
        f"Confirmation HTTP status: {status}",
        f"Confirmation error category: {expected_category}",
    ]
    assert captured.err == ""
    for sensitive in ("patient", "secret-test-api-key", "evidence text", "profile-run", "doc-run", "storage/path"):
        assert sensitive not in captured.out + captured.err


def test_confirmation_rpc_diagnostic_allows_only_known_sqlstate(capsys):
    _report_confirmation_response(SimpleNamespace(status_code=503), rpc_sqlstate="22023")
    known = capsys.readouterr()
    assert "Confirmation RPC SQLSTATE: 22023" in known.out
    assert "Confirmation RPC error category: validation_or_state_rejected" in known.out

    _report_confirmation_response(
        SimpleNamespace(status_code=503), rpc_sqlstate="secret-patient-document-token"
    )
    unknown = capsys.readouterr()
    assert "Confirmation RPC diagnostic category: unknown" in unknown.out
    assert "secret-patient-document-token" not in unknown.out + unknown.err


def test_unexpected_confirmation_exception_is_replaced_with_safe_category(capsys):
    class FailingApi:
        def post(self, *_args, **_kwargs):
            raise RuntimeError(
                "patient value evidence secret-token profile-id document-id storage/path"
            )

    with pytest.raises(HarnessFailure) as raised:
        _post_confirmation(
            FailingApi(), document_id="document-id", authorization="Bearer secret-token",
            records=[{"test_name": "patient value"}],
        )
    _report_failure(raised.value)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "FAIL: status=stopped category=unexpected_error"
    for sensitive in ("patient", "value", "evidence", "secret-token", "profile-id", "document-id", "storage/path"):
        assert sensitive not in captured.out + captured.err


class _TableQuery:
    def __init__(self, client, table):
        self.client, self.table_name = client, table
        self.filters = []
        self.operation = "select"

    def select(self, *_args):
        self.operation = "select"
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def execute(self):
        if self.client.fail_database_operation == (self.table_name, self.operation):
            raise RuntimeError(self.client.sensitive_failure_message)
        if self.operation == "select":
            rows = self.client.rows.get(self.table_name, [])
            for key, value in self.filters:
                rows = [row for row in rows if str(row.get(key)) == str(value)]
            return SimpleNamespace(data=rows)
        self.client.deleted.append((self.table_name, tuple(self.filters)))
        return SimpleNamespace(data=[])


class _CleanupStorage:
    def __init__(self, client):
        self.client = client

    def from_(self, _bucket):
        return self

    def remove(self, paths):
        if self.client.fail_storage_cleanup:
            raise RuntimeError(self.client.sensitive_failure_message)
        self.client.removed_paths.extend(paths)


class _CleanupClient:
    def __init__(self, rows, fail_storage_cleanup=False, fail_database_operation=None):
        self.rows = rows
        self.fail_storage_cleanup = fail_storage_cleanup
        self.fail_database_operation = fail_database_operation
        self.sensitive_failure_message = (
            "Glucose 91 mg/dL Synthetic Person secret-test-api-key "
            "profile-run doc-run synthetic-run.pdf user-a/doc-run.pdf"
        )
        self.storage = _CleanupStorage(self)
        self.removed_paths = []
        self.deleted = []

    def table(self, name):
        return _TableQuery(self, name)


def test_cleanup_recovers_lost_response_by_exact_profile_and_filename():
    user_id, profile_id, document_id = "user-a", "profile-run", "doc-run"
    filename, path = "synthetic-run.pdf", f"{user_id}/{document_id}.pdf"
    client = _CleanupClient({"medical_documents": [{
        "id": document_id, "profile_id": profile_id, "file_name": filename,
        "storage_path": path,
    }]})
    recovered = cleanup_test_artifacts(
        client, user_id=user_id, profile_id=profile_id, document_id=document_id,
        file_name=filename, expected_storage_path=path,
    )
    assert recovered == [document_id]
    assert client.removed_paths == [path]
    assert ("medical_documents", (("id", document_id), ("profile_id", profile_id), ("file_name", filename))) in client.deleted
    assert any(table == "health_profiles" for table, _ in client.deleted)


def test_storage_cleanup_failure_is_sanitized_and_preserves_database_pointers(capsys):
    client = _CleanupClient({"medical_documents": []}, fail_storage_cleanup=True)
    with pytest.raises(HarnessFailure) as raised:
        cleanup_test_artifacts(
            client, user_id="user-a", profile_id="profile-run", document_id="doc-run",
            file_name="synthetic-run.pdf", expected_storage_path="user-a/doc-run.pdf",
        )
    _report_failure(raised.value)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "FAIL: status=incomplete category=storage_cleanup_failed"
    assert client.deleted == []


def test_cleanup_rejects_unexpected_recovered_storage_path_without_deleting():
    client = _CleanupClient({"medical_documents": [{
        "id": "doc-run", "profile_id": "profile-run", "file_name": "synthetic-run.pdf",
        "storage_path": "user-a/other-object.pdf",
    }]})
    with pytest.raises(HarnessFailure) as raised:
        cleanup_test_artifacts(
            client, user_id="user-a", profile_id="profile-run", document_id="doc-run",
            file_name="synthetic-run.pdf", expected_storage_path="user-a/doc-run.pdf",
        )
    assert raised.value.category == "artifact_scope_mismatch"
    assert client.removed_paths == []
    assert client.deleted == []


def test_database_cleanup_failure_stops_later_deletes_and_hides_details(capsys):
    user_id, profile_id, document_id = "user-a", "profile-run", "doc-run"
    file_name, path = "synthetic-run.pdf", f"{user_id}/{document_id}.pdf"
    client = _CleanupClient(
        {"medical_documents": [{
            "id": document_id, "profile_id": profile_id,
            "file_name": file_name, "storage_path": path,
        }]},
        fail_database_operation=("health_records", "delete"),
    )
    with pytest.raises(HarnessFailure) as raised:
        cleanup_test_artifacts(
            client, user_id=user_id, profile_id=profile_id, document_id=document_id,
            file_name=file_name, expected_storage_path=path,
        )
    _report_failure(raised.value)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "FAIL: status=incomplete category=database_cleanup_failed"
    assert client.removed_paths == [path]
    assert client.deleted == []
    assert all(
        secret not in captured.out + captured.err
        for secret in client.sensitive_failure_message.split()
    )


def test_unexpected_failure_diagnostic_hides_exception_text(capsys):
    sensitive_message = (
        "Glucose 91 mg/dL Metformin Synthetic evidence text Synthetic Person "
        "api-key-secret user-a profile-run doc-run synthetic-run.pdf user-a/doc-run.pdf"
    )
    _report_failure(RuntimeError(sensitive_message))
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "FAIL: status=stopped category=unexpected_error"
    assert all(value not in captured.err for value in sensitive_message.split())


def test_storage_success_metadata_failure_compensates_exact_object():
    class FailingInsert:
        def execute(self):
            raise RuntimeError("simulated insert failure")

    class FailingDb:
        def __init__(self):
            self.uploaded = []
            self.removed = []
            self.storage = self

        def from_(self, _bucket):
            return self

        def upload(self, path, *_args, **_kwargs):
            self.uploaded.append(path)

        def remove(self, paths):
            self.removed.extend(paths)

        def table(self, _table):
            class InsertBuilder:
                def insert(self, _payload):
                    return FailingInsert()
            return InsertBuilder()

    db = FailingDb()
    with pytest.raises(persistence.PersistenceError, match="save document metadata"):
        persistence.persist_document(
            db, user_id="user-a", profile_id=uuid4(), document_type="lab_report",
            file_name="synthetic.pdf", pdf_bytes=b"%PDF-synthetic", extraction={},
        )
    assert db.uploaded and db.removed == db.uploaded

class _RetryStorage:
    def __init__(self, pdf_bytes=b"%PDF-synthetic", error=None):
        self.pdf_bytes = pdf_bytes
        self.error = error
        self.downloaded_path = None

    def from_(self, bucket):
        assert bucket == persistence.BUCKET
        return self

    def download(self, path):
        self.downloaded_path = path
        if self.error:
            raise self.error
        return self.pdf_bytes


class _RetryClient:
    def __init__(self, document, owner="user-a", storage=None):
        self.document = document
        self.owner = owner
        self.storage = storage or _RetryStorage()
        self.queries = []

    def table(self, name):
        assert name in ("medical_documents", "health_profiles")
        if name == "medical_documents":
            rows = [self.document]
        else:
            rows = [{
                "id": self.document["profile_id"],
                "user_id": self.owner,
            }]
        query = _DocumentQuery(rows)
        self.queries.append((name, query))
        return query


def _retry_document(status="pending"):
    return {
        "id": str(uuid4()),
        "profile_id": str(uuid4()),
        "document_type": "lab_report",
        "file_name": "synthetic-report.pdf",
        "storage_path": "user-a/document.pdf",
        "extraction_status": status,
    }


def test_retry_pending_document_downloads_original_pdf():
    document = _retry_document()
    storage = _RetryStorage()
    client = _RetryClient(document, storage=storage)

    result_document, pdf_bytes = persistence.get_pending_document_for_retry(
        client,
        document_id=UUID(document["id"]),
        user_id="user-a",
    )

    assert result_document == document
    assert pdf_bytes == b"%PDF-synthetic"
    assert storage.downloaded_path == document["storage_path"]


def test_retry_rejects_document_owned_by_another_user():
    document = _retry_document()
    client = _RetryClient(document, owner="user-b")

    with pytest.raises(LookupError):
        persistence.get_pending_document_for_retry(
            client,
            document_id=UUID(document["id"]),
            user_id="user-a",
        )

    assert client.storage.downloaded_path is None


def test_retry_rejects_document_not_in_pending_state():
    document = _retry_document(status="pending_confirmation")
    client = _RetryClient(document)

    with pytest.raises(ValueError, match="Only pending"):
        persistence.get_pending_document_for_retry(
            client,
            document_id=UUID(document["id"]),
            user_id="user-a",
        )

    assert client.storage.downloaded_path is None


def test_retry_handles_storage_download_failure():
    document = _retry_document()
    storage = _RetryStorage(error=RuntimeError("synthetic storage failure"))
    client = _RetryClient(document, storage=storage)

    with pytest.raises(
        persistence.PersistenceError,
        match="Could not retrieve",
    ):
        persistence.get_pending_document_for_retry(
            client,
            document_id=UUID(document["id"]),
            user_id="user-a",
        )

def test_retry_endpoint_returns_404_for_missing_document(
    authenticated_client, monkeypatch
):
    from backend.routes import documents as document_routes
    app.dependency_overrides[get_current_user_supabase_client] = (
    lambda: object()
)
    document_id = uuid4()

    def fake_retry(*args, **kwargs):
        raise LookupError("Document not found.")

    monkeypatch.setattr(
        document_routes,
        "get_pending_document_for_retry",
        fake_retry,
    )

    response = authenticated_client.post(
        f"/api/v1/documents/{document_id}/retry-extraction"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found."


def test_retry_endpoint_keeps_document_pending_when_gemini_fails(
    authenticated_client, monkeypatch
):
    from backend.routes import documents as document_routes
    app.dependency_overrides[get_current_user_supabase_client] = (
    lambda: object()
)
    document_id = uuid4()
    profile_id = uuid4()

    document = {
        "id": str(document_id),
        "profile_id": str(profile_id),
        "document_type": "lab_report",
        "file_name": "synthetic-report.pdf",
        "storage_path": "user-a/synthetic-report.pdf",
        "extraction_status": "pending",
    }

    monkeypatch.setattr(
        document_routes,
        "get_pending_document_for_retry",
        lambda *args, **kwargs: (document, b"%PDF-synthetic"),
    )

    pdf_data = SimpleNamespace(
        pages=[SimpleNamespace(text="Synthetic lab report text")]
    )

    monkeypatch.setattr(
        document_routes,
        "extract_text_from_pdf",
        lambda *args, **kwargs: pdf_data,
    )
    monkeypatch.setattr(
        document_routes,
        "extract_ocr_text",
        lambda *args, **kwargs: pdf_data,
    )

    def fake_gemini(*args, **kwargs):
        raise document_routes.AiProviderError("Synthetic provider failure")

    monkeypatch.setattr(
        document_routes,
        "extract_structured_medical_data",
        fake_gemini,
    )

    response = authenticated_client.post(
        f"/api/v1/documents/{document_id}/retry-extraction"
    )

    assert response.status_code == 200
    result = response.json()

    assert result["document_id"] == str(document_id)
    assert result["profile_id"] == str(profile_id)
    assert result["extraction_status"] == "pending"
    assert result["extraction"] is None
    assert "retry later" in result["message"].lower()
