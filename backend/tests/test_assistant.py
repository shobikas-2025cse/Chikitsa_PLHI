import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app
from backend.routes import assistant as assistant_route
from backend.services.copilot_service import CopilotService

USER_ID = "11111111-1111-4111-8111-111111111111"
OTHER_USER_ID = "22222222-2222-4222-8222-222222222222"
PROFILE_ID = "33333333-3333-4333-8333-333333333333"
OTHER_PROFILE_ID = "44444444-4444-4444-8444-444444444444"


class FakeResponse:
    def __init__(self, data, count=None):
        self.data = data
        self.count = count


class FakeQuery:
    def __init__(self, client, table):
        self.client = client
        self.table_name = table
        self.filters = []
        self.orderings = []
        self.start = 0
        self.end = 999
        self.operation = "select"
        self.payload = None
        self.single_result = False

    def select(self, fields, **kwargs):
        return self

    def insert(self, payload):
        self.operation, self.payload = "insert", payload
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def in_(self, key, values):
        self.filters.append((key, values))
        return self

    def order(self, key, desc=False):
        self.orderings.append((key, desc))
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        return self

    def limit(self, amount):
        self.end = self.start + amount - 1
        return self

    def single(self):
        self.single_result = True
        return self

    def execute(self):
        self.client.executions.append((self.operation, self.table_name, list(self.filters)))
        if self.operation == "insert":
            payloads = self.payload if isinstance(self.payload, list) else [self.payload]
            inserted = []
            for payload in payloads:
                now = self.client.next_time()
                row = {
                    "id": str(uuid4()),
                    "created_at": now,
                    "updated_at": now,
                    **payload,
                }
                self.client.tables[self.table_name].append(row)
                inserted.append(row)
            data = inserted[0] if self.single_result and inserted else inserted
            return FakeResponse(data, len(inserted))

        rows = list(self.client.tables[self.table_name])
        for key, value in self.filters:
            if isinstance(value, list):
                rows = [row for row in rows if row.get(key) in value]
            else:
                rows = [row for row in rows if row.get(key) == value]
        for key, descending in reversed(self.orderings):
            rows.sort(key=lambda row: row.get(key) or "", reverse=descending)
        count = len(rows)
        selected = rows[self.start : self.end + 1]
        if self.operation == "delete":
            selected_ids = {row.get("id") for row in selected}
            self.client.tables[self.table_name] = [
                row for row in self.client.tables[self.table_name]
                if row.get("id") not in selected_ids
            ]
            if self.table_name == "chat_sessions":
                self.client.tables["chat_messages"] = [
                    row for row in self.client.tables["chat_messages"]
                    if row.get("session_id") not in selected_ids
                ]
        if self.single_result:
            selected = selected[0] if selected else None
        return FakeResponse(selected, count)


class FakeRPC:
    def __init__(self, client, name, params):
        self.client, self.name, self.params = client, name, params

    def execute(self):
        self.client.rpc_calls.append((self.name, dict(self.params)))
        if self.name != "persist_chat_turn":
            raise AssertionError(f"Unexpected RPC {self.name}")
        session_id = self.params["p_session_id"]
        session = next((
            row for row in self.client.tables["chat_sessions"]
            if row["id"] == session_id and row["user_id"] == self.client.current_user_id
        ), None)
        if session is None:
            error = RuntimeError("session not found")
            error.code = "P0002"
            raise error
        first_time = self.client.next_time()
        second_time = (datetime.fromisoformat(first_time) + timedelta(microseconds=1)).isoformat()
        staged_rows = [
            {"id": str(uuid4()), "session_id": session_id, "role": "user", "content": self.params["p_user_content"], "sources": [], "created_at": first_time},
            {"id": str(uuid4()), "session_id": session_id, "role": "assistant", "content": self.params["p_assistant_content"], "sources": self.params["p_sources"], "created_at": second_time},
        ]
        # Model one PostgreSQL transaction: a failure after staging the first row commits neither.
        if self.client.rpc_fail_after_staging:
            raise RuntimeError("simulated transaction failure")
        self.client.tables["chat_messages"].extend(staged_rows)
        session["updated_at"] = second_time
        return FakeResponse({"persisted": True}, 1)


class FakeSupabase:
    def __init__(self, include_records=True):
        self.executions = []
        self.rpc_calls = []
        self.rpc_fail_after_staging = False
        self.current_user_id = USER_ID
        self.clock = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.tables = {
            "health_profiles": [
                {"id": PROFILE_ID, "user_id": USER_ID},
                {"id": OTHER_PROFILE_ID, "user_id": OTHER_USER_ID},
            ],
            "medical_documents": [
                {"id": "d1", "profile_id": PROFILE_ID, "file_name": "user-report.pdf", "storage_path": "private/user-report.pdf", "report_date": "2025-04-01", "document_type": "lab", "extraction_status": "complete"},
                {"id": "d2", "profile_id": OTHER_PROFILE_ID, "file_name": "OTHER_USER_SECRET.pdf", "storage_path": "private/other.pdf", "report_date": "2025-05-01", "document_type": "lab", "extraction_status": "complete"},
            ],
            "health_records": ([
                {"id": "r1", "document_id": "d1", "test_name": "Glucose", "value": 90, "unit": "mg/dL", "reference_min": 70, "reference_max": 99, "status": "normal", "verified": True, "created_at": "2025-04-02"},
                {"id": "r2", "document_id": "d1", "test_name": "Glucose", "value": 999, "unit": "mg/dL", "reference_min": None, "reference_max": None, "status": "unverified-marker", "verified": False, "created_at": "2025-04-03"},
                {"id": "r3", "document_id": "d2", "test_name": "Glucose", "value": 888, "unit": "mg/dL", "reference_min": None, "reference_max": None, "status": "other-user-marker", "verified": True, "created_at": "2025-05-02"},
            ] if include_records else []),
            "chat_sessions": [],
            "chat_messages": [],
        }

    def next_time(self):
        self.clock += timedelta(microseconds=1)
        return self.clock.isoformat()

    def table(self, name):
        return FakeQuery(self, name)

    def rpc(self, name, params):
        return FakeRPC(self, name, params)


class FakeGemini:
    def __init__(self, response_text=None, error=None):
        self.response_text = response_text
        self.error = error
        self.calls = []
        self.models = self

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.response_text)


class AssistantEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeSupabase()
        self.fake_gemini = FakeGemini(json.dumps({
            "answer": "Your verified report records glucose at 90 mg/dL.",
            "sufficient_information": True,
            "source_record_ids": ["r1"],
        }))
        self.previous_service = assistant_route.copilot_service
        assistant_route.copilot_service = CopilotService(
            gemini_client_factory=lambda api_key: self.fake_gemini
        )
        app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER_ID}
        app.dependency_overrides[get_current_user_supabase_client] = lambda: self.client
        self.settings_patch = patch(
            "backend.services.copilot_service.get_settings",
            return_value=SimpleNamespace(gemini_api_key=SecretStr("test-key")),
        )
        self.settings_patch.start()
        self.http = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        assistant_route.copilot_service = self.previous_service
        self.settings_patch.stop()

    def create_session(self, client=None):
        response = self.http.post("/api/v1/assistant/sessions")
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["session"]

    def test_authenticated_chat_preserves_contract_and_persists_sources(self):
        response = self.http.post("/api/v1/assistant/chat", json={"question": "What is my glucose result?"})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertIn("90 mg/dL", body["answer"])
        self.assertTrue(body["sufficient_information"])
        self.assertEqual(body["sources"], [{
            "record_id": "r1", "report_name": "user-report.pdf",
            "report_date": "2025-04-01", "test_name": "Glucose",
        }])
        self.assertIn("session_id", body)
        messages = self.client.tables["chat_messages"]
        self.assertEqual([message["role"] for message in messages], ["user", "assistant"])
        self.assertLess(messages[0]["created_at"], messages[1]["created_at"])
        self.assertEqual(messages[0]["content"], "What is my glucose result?")
        self.assertEqual(messages[1]["sources"], body["sources"])
        self.assertEqual(len(self.client.rpc_calls), 1)
        prompt = self.fake_gemini.calls[0]["contents"]
        self.assertIn("user-report.pdf", prompt)
        self.assertNotIn("OTHER_USER_SECRET", prompt)
        self.assertNotIn("unverified-marker", prompt)
        self.assertNotIn("other-user-marker", prompt)
        self.assertNotIn("Prior conversation context", prompt)
        self.assertEqual(self.fake_gemini.calls[0]["model"], "gemini-3.8-flash")

    def test_unauthenticated_requests_are_rejected(self):
        app.dependency_overrides.pop(get_authenticated_user)
        session_id = str(uuid4())
        requests = [
            self.http.get("/api/v1/assistant/sessions"),
            self.http.get(f"/api/v1/assistant/sessions/{session_id}"),
            self.http.post("/api/v1/assistant/sessions"),
            self.http.delete(f"/api/v1/assistant/sessions/{session_id}"),
            self.http.post("/api/v1/assistant/chat", json={"question": "What is my result?"}),
        ]
        self.assertTrue(all(response.status_code == 401 for response in requests))

    def test_empty_records_return_insufficient_answer_and_are_saved(self):
        self.client.tables["health_records"] = []
        response = self.http.post("/api/v1/assistant/chat", json={"question": "What is my glucose?"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["sufficient_information"])
        self.assertEqual(response.json()["sources"], [])
        self.assertEqual(self.fake_gemini.calls, [])
        self.assertEqual([row["role"] for row in self.client.tables["chat_messages"]], ["user", "assistant"])

    def test_question_with_no_supported_records_gets_safe_fallback(self):
        self.fake_gemini.response_text = json.dumps({
            "answer": "unsupported text", "sufficient_information": False,
            "source_record_ids": [],
        })
        response = self.http.post("/api/v1/assistant/chat", json={"question": "What is my glucose?"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["sufficient_information"])
        self.assertIn("sufficient verified health record information", response.json()["answer"])
        self.assertEqual(response.json()["sources"], [])
        self.assertEqual(len(self.client.tables["chat_messages"]), 2)

    def test_gemini_failure_creates_no_session_or_messages(self):
        self.fake_gemini.error = RuntimeError("provider failure")
        response = self.http.post("/api/v1/assistant/chat", json={"question": "What is my glucose?"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.client.tables["chat_sessions"], [])
        self.assertEqual(self.client.tables["chat_messages"], [])

    def test_missing_gemini_key_does_not_create_history(self):
        with patch("backend.services.copilot_service.get_settings", return_value=SimpleNamespace(gemini_api_key=None)):
            response = self.http.post("/api/v1/assistant/chat", json={"question": "What is my glucose?"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.client.tables["chat_sessions"], [])
        self.assertEqual(self.client.tables["chat_messages"], [])

    def test_atomic_persistence_failure_leaves_no_partial_turn(self):
        session = self.create_session()
        self.client.rpc_fail_after_staging = True
        response = self.http.post("/api/v1/assistant/chat", json={
            "question": "What is my glucose?", "session_id": session["id"],
        })
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.client.tables["chat_messages"], [])

    def test_chat_continues_owned_session_and_appends_both_messages(self):
        session = self.create_session()
        response = self.http.post("/api/v1/assistant/chat", json={
            "question": "What is my glucose?", "session_id": session["id"],
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["session_id"], session["id"])
        self.assertEqual([row["role"] for row in self.client.tables["chat_messages"]], ["user", "assistant"])
        self.assertEqual(len(self.client.tables["chat_sessions"]), 1)

    def test_chat_continuation_passes_owned_prior_messages_as_context(self):
        session = self.create_session()
        self.client.tables["chat_messages"] = [
            {"id": str(uuid4()), "session_id": session["id"], "role": "user", "content": "What was my glucose?", "sources": [], "created_at": "2026-01-01T00:00:00+00:00"},
            {"id": str(uuid4()), "session_id": session["id"], "role": "assistant", "content": "Your verified glucose was 90 mg/dL.", "sources": [], "created_at": "2026-01-01T00:00:01+00:00"},
        ]
        response = self.http.post("/api/v1/assistant/chat", json={
            "question": "Can you explain that result?", "session_id": session["id"],
        })
        self.assertEqual(response.status_code, 200, response.text)
        prompt = self.fake_gemini.calls[0]["contents"]
        self.assertIn("What was my glucose?", prompt)
        self.assertIn("Your verified glucose was 90 mg/dL.", prompt)
        self.assertIn("Prior conversation context (not medical evidence)", prompt)
        self.assertEqual(len(self.client.tables["chat_messages"]), 4)

    def test_empty_session_history_allows_new_question_without_context(self):
        session = self.create_session()
        response = self.http.post("/api/v1/assistant/chat", json={
            "question": "What is my glucose?", "session_id": session["id"],
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn("Prior conversation context", self.fake_gemini.calls[0]["contents"])

    def test_gemini_failure_on_continuation_does_not_append_messages(self):
        session = self.create_session()
        self.client.tables["chat_messages"] = [
            {"id": str(uuid4()), "session_id": session["id"], "role": "user", "content": "Earlier question", "sources": [], "created_at": "2026-01-01T00:00:00+00:00"},
        ]
        self.fake_gemini.error = RuntimeError("provider failure")
        response = self.http.post("/api/v1/assistant/chat", json={
            "question": "Follow up", "session_id": session["id"],
        })
        self.assertEqual(response.status_code, 503)
        self.assertEqual(len(self.client.tables["chat_messages"]), 1)

    def test_recognizable_credentials_are_redacted_from_persisted_question(self):
        question = (
            "What is my glucose? api_key=AIza123456789012345678901234 "
            "password: VeryStrongPassw0rd! Bearer abcdefghijklmnopqrstuvwxyz123456"
        )
        response = self.http.post("/api/v1/assistant/chat", json={"question": question})
        self.assertEqual(response.status_code, 200, response.text)
        stored_question = self.client.tables["chat_messages"][0]["content"]
        self.assertNotIn("AIza123456789012345678901234", stored_question)
        self.assertNotIn("VeryStrongPassw0rd!", stored_question)
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz123456", stored_question)
        self.assertIn("[REDACTED]", stored_question)

    def test_ordinary_credential_explanations_are_preserved(self):
        question = (
            "Explain these examples: password: manager; API key: a public identifier; "
            "access_token = short; a password is a secret when it is an actual credential."
        )
        response = self.http.post("/api/v1/assistant/chat", json={"question": question})
        self.assertEqual(response.status_code, 200, response.text)
        stored_question = self.client.tables["chat_messages"][0]["content"]
        self.assertEqual(stored_question, question)

    def test_diagnostic_request_is_refused_and_saved_without_gemini(self):
        response = self.http.post("/api/v1/assistant/chat", json={"question": "Can you diagnose me?"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["sufficient_information"])
        self.assertIn("diagnose", response.json()["answer"])
        self.assertEqual(self.fake_gemini.calls, [])
        self.assertEqual(len(self.client.tables["chat_messages"]), 2)

    def test_unsafe_generated_answer_is_replaced_and_saved_safely(self):
        self.fake_gemini.response_text = json.dumps({
            "answer": "You likely have diabetes.", "sufficient_information": True,
            "source_record_ids": ["r1"],
        })
        response = self.http.post("/api/v1/assistant/chat", json={"question": "What does my result say?"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("diabetes", response.json()["answer"])
        self.assertEqual(self.client.tables["chat_messages"][1]["sources"], [])

    def test_unsupported_numeric_claim_is_replaced(self):
        self.fake_gemini.response_text = json.dumps({
            "answer": "Your verified glucose was 111 mg/dL.", "sufficient_information": True,
            "source_record_ids": ["r1"],
        })
        response = self.http.post("/api/v1/assistant/chat", json={"question": "What does my result say?"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["sufficient_information"])
        self.assertNotIn("111", response.json()["answer"])

    def test_invalid_question_is_rejected(self):
        response = self.http.post("/api/v1/assistant/chat", json={"question": "   "})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.tables["chat_sessions"], [])

    def test_continuation_rejects_other_users_session_before_gemini(self):
        session = self.create_session()
        self.client.current_user_id = OTHER_USER_ID
        app.dependency_overrides[get_authenticated_user] = lambda: {"id": OTHER_USER_ID}
        response = self.http.post("/api/v1/assistant/chat", json={
            "question": "What is my glucose?", "session_id": session["id"],
        })
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.fake_gemini.calls, [])


class ChatHistoryEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeSupabase()
        app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER_ID}
        app.dependency_overrides[get_current_user_supabase_client] = lambda: self.client
        self.http = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def create_session(self):
        response = self.http.post("/api/v1/assistant/sessions")
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["session"]

    def test_session_creation_associates_authenticated_user(self):
        session = self.create_session()
        self.assertEqual(session["user_id"], USER_ID)
        self.assertEqual(len(self.client.tables["chat_sessions"]), 1)

    def test_session_list_pagination_has_stable_updated_at_id_order(self):
        self.client.tables["chat_sessions"] = [
            {"id": str(UUID(int=i)), "user_id": USER_ID, "created_at": "2026-01-01T00:00:00+00:00", "updated_at": stamp}
            for i, stamp in [(1, "2026-01-01T00:00:00+00:00"), (2, "2026-01-03T00:00:00+00:00"), (3, "2026-01-02T00:00:00+00:00")]
        ]
        response = self.http.get("/api/v1/assistant/sessions?limit=2&offset=1")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual([row["id"] for row in body["sessions"]], [str(UUID(int=3)), str(UUID(int=1))])
        self.assertEqual(body["count"], 2)
        self.assertEqual(body["pagination"], {"limit": 2, "offset": 1, "total": 3, "has_more": False})

    def test_message_history_is_chronological_and_paginated(self):
        session = self.create_session()
        session_id = session["id"]
        self.client.tables["chat_messages"] = [
            {"id": str(UUID(int=i)), "session_id": session_id, "role": role, "content": str(i), "sources": [], "created_at": stamp}
            for i, role, stamp in [
                (1, "user", "2026-01-01T00:00:00+00:00"),
                (2, "assistant", "2026-01-01T00:00:01+00:00"),
                (3, "user", "2026-01-01T00:00:02+00:00"),
            ]
        ]
        response = self.http.get(f"/api/v1/assistant/sessions/{session_id}?limit=2&offset=1")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual([message["content"] for message in body["messages"]], ["2", "3"])
        self.assertEqual(body["pagination"]["total"], 3)
        self.assertTrue(body["pagination"]["has_more"] is False)

    def test_cross_user_session_read_and_delete_return_404(self):
        session = self.create_session()
        session_id = session["id"]
        self.client.current_user_id = OTHER_USER_ID
        app.dependency_overrides[get_authenticated_user] = lambda: {"id": OTHER_USER_ID}
        self.assertEqual(self.http.get(f"/api/v1/assistant/sessions/{session_id}").status_code, 404)
        self.assertEqual(self.http.delete(f"/api/v1/assistant/sessions/{session_id}").status_code, 404)
        self.assertEqual(len(self.client.tables["chat_sessions"]), 1)

    def test_deleting_owned_session_cascades_its_messages(self):
        session = self.create_session()
        self.client.tables["chat_messages"].append({
            "id": str(uuid4()), "session_id": session["id"], "role": "user",
            "content": "question", "sources": [], "created_at": self.client.next_time(),
        })
        response = self.http.delete(f"/api/v1/assistant/sessions/{session['id']}")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.tables["chat_sessions"], [])
        self.assertEqual(self.client.tables["chat_messages"], [])

    def test_unowned_session_is_hidden_from_session_list(self):
        self.create_session()
        self.client.current_user_id = OTHER_USER_ID
        app.dependency_overrides[get_authenticated_user] = lambda: {"id": OTHER_USER_ID}
        response = self.http.get("/api/v1/assistant/sessions")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sessions"], [])


if __name__ == "__main__":
    unittest.main()
