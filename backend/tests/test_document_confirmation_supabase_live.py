from types import SimpleNamespace

import pytest

from backend.integration_tests.document_confirmation_supabase_live import (
    HarnessFailure,
    _report_failure,
    cleanup_confirmation_artifacts,
    pending_document_payload,
    post_confirmation,
    report_confirmation_response,
    synthetic_confirmed_records,
    verify_user_b_isolation,
)


def test_pending_document_payload_uses_only_minimal_review_ready_schema():
    payload = pending_document_payload(
        profile_id="profile-generated", document_id="document-generated",
        file_name="synthetic-run.json",
    )
    assert set(payload) == {
        "id", "profile_id", "document_type", "file_name", "storage_path",
        "report_date", "extraction_status", "extracted_data",
    }
    assert payload["storage_path"] is None
    assert payload["extraction_status"] == "pending_confirmation"
    assert payload["extracted_data"] == {
        "extraction_status": "completed",
        "verification_status": "pending_user_confirmation",
    }
    records = synthetic_confirmed_records()
    assert len(records) == 1
    assert "verified" not in records[0]


def test_confirmation_post_uses_user_bearer_and_expected_contract_without_logging(capsys):
    class FakeApi:
        def __init__(self):
            self.call = None

        def post(self, path, *, headers, json):
            self.call = (path, headers, json)
            return SimpleNamespace(status_code=200)

    api = FakeApi()
    response = post_confirmation(
        api, document_id="generated-document-id", token="sensitive-test-token",
        records=synthetic_confirmed_records(),
    )
    assert response.status_code == 200
    assert api.call[0] == "/api/v1/documents/generated-document-id/confirm"
    assert api.call[1] == {"Authorization": "Bearer sensitive-test-token"}
    assert set(api.call[2]) == {"records"}
    output = capsys.readouterr()
    assert output.out == output.err == ""


@pytest.mark.parametrize(
    ("status", "category"),
    [(200, "none"), (404, "document_not_found_or_not_owned"), (422, "validation_or_rpc_rejected"), (503, "server_error")],
)
def test_confirmation_diagnostics_never_read_or_print_body(capsys, status, category):
    response = SimpleNamespace(
        status_code=status,
        json=lambda: (_ for _ in ()).throw(RuntimeError(
            "synthetic medical value secret credential document id Storage path"
        )),
    )
    assert report_confirmation_response(response) == (status, category)
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [
        f"Confirmation HTTP status: {status}",
        f"Confirmation error category: {category}",
    ]
    assert captured.err == ""
    for sensitive in ("medical", "value", "secret", "credential", "document id", "Storage path"):
        assert sensitive not in captured.out + captured.err


class _Query:
    def __init__(self, client, table):
        self.client, self.table = client, table
        self.operation = "select"
        self.filters = []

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
        if self.client.fail_on == (self.table, self.operation):
            raise RuntimeError(self.client.sensitive_error)
        if self.operation == "select":
            rows = self.client.rows.get(self.table, [])
            for key, value in self.filters:
                rows = [row for row in rows if str(row.get(key)) == str(value)]
            return SimpleNamespace(data=rows)
        self.client.deleted.append((self.table, tuple(self.filters)))
        rows = self.client.rows.get(self.table, [])
        remaining = [
            row for row in rows
            if not all(str(row.get(key)) == str(value) for key, value in self.filters)
        ]
        self.client.rows[self.table] = remaining
        return SimpleNamespace(data=[])


class _NoStorageAccess:
    def __getattr__(self, _name):
        raise AssertionError("confirmation-only harness must not use Storage")


class _FakeSupabase:
    def __init__(self, rows, fail_on=None):
        self.rows = rows
        self.fail_on = fail_on
        self.sensitive_error = "medical value token profile-id document-id filename Storage path"
        self.deleted = []
        self.storage = _NoStorageAccess()

    def table(self, table):
        return _Query(self, table)


def test_cleanup_deletes_only_exact_generated_rows_and_never_calls_storage():
    user_id, profile_id = "user-generated", "profile-generated"
    document_id, file_name, profile_name = "document-generated", "synthetic-run.json", "Synthetic run"
    client = _FakeSupabase({
        "medical_documents": [{
            "id": document_id, "profile_id": profile_id, "file_name": file_name,
            "storage_path": None,
        }],
        "health_profiles": [{
            "id": profile_id, "user_id": user_id, "full_name": profile_name,
        }],
        "health_records": [{"id": "record-generated", "document_id": document_id}],
    })
    assert cleanup_confirmation_artifacts(
        client, user_id=user_id, profile_id=profile_id, profile_name=profile_name,
        document_id=document_id, file_name=file_name,
    )
    assert [table for table, _filters in client.deleted] == [
        "health_records", "medical_documents", "health_profiles",
    ]
    assert client.deleted[0][1] == (("document_id", document_id),)
    assert client.deleted[1][1] == (
        ("id", document_id), ("profile_id", profile_id), ("file_name", file_name),
    )
    assert client.deleted[2][1] == (
        ("id", profile_id), ("user_id", user_id), ("full_name", profile_name),
    )


def test_cleanup_scope_mismatch_aborts_before_any_deletion():
    client = _FakeSupabase({"medical_documents": [{
        "id": "unexpected-document", "profile_id": "profile-generated",
        "file_name": "synthetic-run.json", "storage_path": None,
    }]})
    with pytest.raises(HarnessFailure) as raised:
        cleanup_confirmation_artifacts(
            client, user_id="user-generated", profile_id="profile-generated",
            profile_name="Synthetic run", document_id="document-generated",
            file_name="synthetic-run.json",
        )
    assert raised.value.category == "artifact_scope_mismatch"
    assert client.deleted == []


def test_cleanup_database_failure_stops_following_deletes_and_hides_error(capsys):
    user_id, profile_id, document_id = "user-generated", "profile-generated", "document-generated"
    file_name, profile_name = "synthetic-run.json", "Synthetic run"
    client = _FakeSupabase({"medical_documents": [{
        "id": document_id, "profile_id": profile_id,
        "file_name": file_name, "storage_path": None,
    }]}, fail_on=("health_records", "delete"))
    with pytest.raises(HarnessFailure) as raised:
        cleanup_confirmation_artifacts(
            client, user_id=user_id, profile_id=profile_id, profile_name=profile_name,
            document_id=document_id, file_name=file_name,
        )
    _report_failure(raised.value)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "FAIL: status=incomplete category=database_cleanup_failed"
    assert client.deleted == []
    for sensitive in client.sensitive_error.split():
        assert sensitive not in captured.out + captured.err


def test_document_delete_failure_does_not_delete_generated_profile():
    user_id, profile_id, document_id = "user-generated", "profile-generated", "document-generated"
    file_name, profile_name = "synthetic-run.json", "Synthetic run"
    client = _FakeSupabase({
        "medical_documents": [{
            "id": document_id, "profile_id": profile_id,
            "file_name": file_name, "storage_path": None,
        }],
        "health_profiles": [{
            "id": profile_id, "user_id": user_id, "full_name": profile_name,
        }],
        "health_records": [{"id": "record-generated", "document_id": document_id}],
    }, fail_on=("medical_documents", "delete"))
    with pytest.raises(HarnessFailure) as raised:
        cleanup_confirmation_artifacts(
            client, user_id=user_id, profile_id=profile_id, profile_name=profile_name,
            document_id=document_id, file_name=file_name,
        )
    assert raised.value.category == "database_cleanup_failed"
    assert [table for table, _filters in client.deleted] == ["health_records"]
    assert client.rows["medical_documents"]
    assert client.rows["health_profiles"]


def test_user_b_queries_only_generated_document_and_record_ids():
    class FakeClient:
        def __init__(self):
            self.calls = []

        def table(self, name):
            client = self

            class Query:
                def __init__(self):
                    self.filters = []

                def select(self, _fields):
                    return self

                def eq(self, key, value):
                    self.filters.append((key, value))
                    return self

                def execute(self):
                    client.calls.append((name, tuple(self.filters)))
                    return SimpleNamespace(data=[])

            return Query()

    client = FakeClient()
    verify_user_b_isolation(client, "document-generated")
    assert client.calls == [
        ("medical_documents", (("id", "document-generated"),)),
        ("health_records", (("document_id", "document-generated"),)),
    ]
