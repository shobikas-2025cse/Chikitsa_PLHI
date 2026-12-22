from __future__ import annotations

from datetime import date
import json
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app
from backend.routes import assistant as assistant_route
from backend.services.copilot_service import CopilotService

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


class _Response:
    def __init__(self, data, count=None):
        self.data = data
        self.count = count


class _Query:
    def __init__(self, db, table: str) -> None:
        self.db = db
        self.table = table
        self.filters: list[tuple[str, object]] = []
        self.gte_filters: list[tuple[str, object]] = []
        self.lte_filters: list[tuple[str, object]] = []
        self.insert_payload = None
        self.update_payload = None
        self.select_fields = "*"
        self.limit_n = None
        self.range_bounds = None
        self.single_row = False
        self.count_requested = False

    def select(self, fields="*", count=None):
        self.select_fields = fields
        self.count_requested = count == "exact"
        return self

    def eq(self, key: str, value: object):
        self.filters.append((key, value))
        return self

    def in_(self, key: str, values):
        self.filters.append((key, list(values)))
        return self

    def gte(self, key: str, value):
        self.gte_filters.append((key, value))
        return self

    def lte(self, key: str, value):
        self.lte_filters.append((key, value))
        return self

    def limit(self, n: int):
        self.limit_n = n
        return self

    def range(self, start: int, end: int):
        self.range_bounds = (start, end)
        return self

    def single(self):
        self.single_row = True
        return self

    def insert(self, payload):
        self.insert_payload = payload
        return self

    def update(self, payload):
        self.update_payload = payload
        return self

    def execute(self):
        table_rows = self.db.tables[self.table]
        if self.insert_payload is not None:
            row = dict(self.insert_payload)
            row.setdefault("id", str(uuid4()))
            row.setdefault("created_at", "2026-12-01T00:00:00Z")
            row.setdefault("updated_at", "2026-12-01T00:00:00Z")
            table_rows.append(row)
            return _Response(dict(row) if self.single_row else [dict(row)], 1)

        matched = []
        for row in table_rows:
            ok = True
            for key, val in self.filters:
                if isinstance(val, list):
                    if row.get(key) not in val:
                        ok = False
                        break
                elif str(row.get(key)) != str(val) and row.get(key) != val:
                    ok = False
                    break
            if not ok:
                continue
            for key, val in self.gte_filters:
                if row.get(key) is None or str(row.get(key)) < str(val):
                    ok = False
                    break
            if not ok:
                continue
            for key, val in self.lte_filters:
                if row.get(key) is None or str(row.get(key)) > str(val):
                    ok = False
                    break
            if ok:
                matched.append(row)

        if self.update_payload is not None:
            updated_rows = []
            for row in matched:
                row.update(self.update_payload)
                updated_rows.append(dict(row))
            return _Response(updated_rows, len(updated_rows) if self.count_requested else None)

        total = len(matched)
        result = [dict(r) for r in matched]
        if self.range_bounds is not None:
            start, end = self.range_bounds
            result = result[start : end + 1]
        if self.limit_n is not None:
            result = result[: self.limit_n]
        if self.single_row:
            return _Response(result[0] if result else None, total if self.count_requested else None)
        return _Response(result, total if self.count_requested else None)


class _FakeSupabase:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {
            "health_profiles": [],
            "medical_documents": [],
            "health_records": [],
            "prescription_items": [],
            "chat_sessions": [],
            "chat_messages": [],
        }

    def table(self, name: str) -> _Query:
        return _Query(self, name)

    def rpc(self, _name: str, params: dict):
        self.tables["chat_messages"].append(dict(params))
        return SimpleNamespace(execute=lambda: _Response([{"ok": True}], 1))


def _client(db: _FakeSupabase, user_id: str = USER_A) -> TestClient:
    app.dependency_overrides[get_authenticated_user] = lambda: {"id": user_id}
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db
    return TestClient(app)


def test_add_edit_archive_restore_family_profile_and_dynamic_age() -> None:
    db = _FakeSupabase()
    client = _client(db, USER_A)
    try:
        dob_year = date.today().year - 58
        dob_str = f"{dob_year}-01-01"
        res_create = client.post(
            "/api/v1/profiles",
            json={
                "full_name": "Ramasamy",
                "relationship": "father",
                "date_of_birth": dob_str,
                "sex_category": "male",
            },
        )
        assert res_create.status_code == 201, res_create.text
        created = res_create.json()["profile"]
        assert created["full_name"] == "Ramasamy"
        assert created["relationship"] == "father"
        assert created["date_of_birth"] == dob_str
        assert created["age_years"] == 58
        assert created["sex_category"] == "male"
        assert created["is_archived"] is False

        # Never infer sex or DOB from name when omitted
        res_unspec = client.post(
            "/api/v1/profiles",
            json={"full_name": "Meena", "relationship": "mother"},
        )
        assert res_unspec.status_code == 201
        mother = res_unspec.json()["profile"]
        assert mother["sex_category"] is None
        assert mother["age_years"] is None

        # Reject future DOB and inconsistent pregnancy for male
        assert (
            client.post(
                "/api/v1/profiles",
                json={"full_name": "Bad DOB", "relationship": "child", "date_of_birth": "2099-01-01"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/profiles",
                json={
                    "full_name": "Bad Sex Preg",
                    "relationship": "father",
                    "sex_category": "male",
                    "pregnancy_status": "pregnant_trimester_1",
                },
            ).status_code
            == 422
        )

        # Edit mother profile
        res_patch = client.patch(
            f"/api/v1/profiles/{mother['id']}",
            json={"full_name": "Meenakshi", "sex_category": "female"},
        )
        assert res_patch.status_code == 200
        assert res_patch.json()["profile"]["full_name"] == "Meenakshi"
        assert res_patch.json()["profile"]["sex_category"] == "female"

        # Archive hides from active list by default, retains on include_archived=true, restores cleanly
        res_arch = client.post(f"/api/v1/profiles/{mother['id']}/archive")
        assert res_arch.status_code == 200
        assert res_arch.json()["profile"]["is_archived"] is True

        active_list = client.get("/api/v1/profiles").json()
        assert active_list["count"] == 1
        assert active_list["archived_count"] == 1

        full_list = client.get("/api/v1/profiles?include_archived=true").json()
        assert full_list["count"] == 2

        res_restore = client.post(f"/api/v1/profiles/{mother['id']}/restore")
        assert res_restore.status_code == 200
        assert res_restore.json()["profile"]["is_archived"] is False
    finally:
        app.dependency_overrides.clear()


def test_family_profile_isolation_across_records_trends_dashboard_copilot_and_other_account() -> None:
    db = _FakeSupabase()
    p_self = str(uuid4())
    p_father = str(uuid4())
    p_other_user = str(uuid4())

    db.tables["health_profiles"].extend(
        [
            {"id": p_self, "user_id": USER_A, "full_name": "Self Member", "relationship": "self"},
            {"id": p_father, "user_id": USER_A, "full_name": "Father Member", "relationship": "father"},
            {"id": p_other_user, "user_id": USER_B, "full_name": "Other User", "relationship": "self"},
        ]
    )

    doc_self = str(uuid4())
    doc_father = str(uuid4())
    doc_other = str(uuid4())
    db.tables["medical_documents"].extend(
        [
            {
                "id": doc_self,
                "profile_id": p_self,
                "document_type": "lab_report",
                "file_name": "self_cbc.pdf",
                "display_name": "Self CBC",
                "report_date": "2026-06-10",
                "extraction_status": "confirmed",
            },
            {
                "id": doc_father,
                "profile_id": p_father,
                "document_type": "lab_report",
                "file_name": "father_cbc.pdf",
                "display_name": "Father CBC",
                "report_date": "2026-07-12",
                "extraction_status": "confirmed",
            },
            {
                "id": doc_other,
                "profile_id": p_other_user,
                "document_type": "lab_report",
                "file_name": "private.pdf",
                "display_name": "Private CBC",
                "report_date": "2026-08-01",
                "extraction_status": "confirmed",
            },
        ]
    )

    db.tables["health_records"].extend(
        [
            {"id": "rec-self", "document_id": doc_self, "test_name": "Haemoglobin", "value": 14.2, "unit": "g/dL", "verified": True},
            {"id": "rec-father", "document_id": doc_father, "test_name": "Haemoglobin", "value": 11.4, "unit": "g/dL", "verified": True},
            {"id": "rec-other", "document_id": doc_other, "test_name": "Haemoglobin", "value": 16.0, "unit": "g/dL", "verified": True},
        ]
    )

    client = _client(db, USER_A)
    try:
        # Dashboard isolation
        dash_self = client.get(f"/api/v1/dashboard/summary?profile_id={p_self}").json()
        assert dash_self["total_medical_documents"] == 1
        assert dash_self["recent_verified_records"][0]["value"] == 14.2

        dash_father = client.get(f"/api/v1/dashboard/summary?profile_id={p_father}").json()
        assert dash_father["total_medical_documents"] == 1
        assert dash_father["recent_verified_records"][0]["value"] == 11.4

        # Timeline / records isolation
        rec_self = client.get(f"/api/v1/records?profile_id={p_self}").json()
        assert [r["value"] for r in rec_self["records"]] == [14.2]

        rec_father = client.get(f"/api/v1/records?profile_id={p_father}").json()
        assert [r["value"] for r in rec_father["records"]] == [11.4]

        # Trends isolation
        trend_father = client.get(
            f"/api/v1/trends?test_name=Haemoglobin&profile_id={p_father}"
        ).json()
        assert [r["value"] for r in trend_father["readings"]] == [11.4]

        # Cross-account access rejected on every endpoint
        assert client.get(f"/api/v1/profiles/{p_other_user}").status_code == 404
        assert client.patch(f"/api/v1/profiles/{p_other_user}", json={"full_name": "Hijack"}).status_code == 404
        assert client.get(f"/api/v1/records?profile_id={p_other_user}").status_code == 404
        assert client.get(f"/api/v1/trends?test_name=Haemoglobin&profile_id={p_other_user}").status_code == 404
        assert client.get(f"/api/v1/dashboard/summary?profile_id={p_other_user}").status_code == 404

        # Upload rejects unowned profile_id
        upload_cross = client.post(
            "/api/v1/documents",
            data={"profile_id": p_other_user, "document_type": "lab_report"},
            files={"file": ("test.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF", "application/pdf")},
        )
        # Note: invalid PDF structure vs missing profile -> either 400 or 404; test valid minimal PDF bytes!
        import pymupdf
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Digital report text with Haemoglobin 13.5 g/dL.")
        valid_pdf = doc.tobytes()
        upload_cross_valid = client.post(
            "/api/v1/documents",
            data={"profile_id": p_other_user, "document_type": "lab_report"},
            files={"file": ("test.pdf", valid_pdf, "application/pdf")},
        )
        assert upload_cross_valid.status_code == 404
        assert upload_cross.status_code in {400, 404}

        # Copilot receives ONLY active profile records
        captured_prompts: list[str] = []

        class _FakeModels:
            def generate_content(self, **kwargs):
                captured_prompts.append(str(kwargs["contents"]))
                json_payload = json.dumps(
                    {
                        "answer": "Recorded Haemoglobin is 11.4 g/dL.",
                        "sufficient_information": True,
                        "source_record_ids": ["rec-father"],
                    }
                )
                return SimpleNamespace(
                    text=json_payload,
                    candidates=[
                        SimpleNamespace(
                            finish_reason="STOP",
                            content=SimpleNamespace(
                                parts=[SimpleNamespace(text=json_payload, thought=False)]
                            ),
                        )
                    ],
                )

        orig_service = assistant_route.copilot_service
        from backend.services import copilot_service as cs_mod
        orig_get_settings = cs_mod.get_settings
        cs_mod.get_settings = lambda: Settings(
            supabase_url="https://test.supabase.co",
            supabase_anon_key="anon",
            cors_allowed_origins="http://localhost:5173",
            gemini_api_key="test-key-value",
        )
        assistant_route.copilot_service = CopilotService(
            gemini_client_factory=lambda _k: SimpleNamespace(models=_FakeModels())
        )
        try:
            res_chat = client.post(
                "/api/v1/assistant/chat",
                json={"question": "What is haemoglobin?", "profile_id": p_father},
            )
            assert res_chat.status_code == 200, res_chat.text
            assert "11.4" in captured_prompts[0]
            assert "14.2" not in captured_prompts[0]
            assert "16.0" not in captured_prompts[0]
        finally:
            assistant_route.copilot_service = orig_service
            cs_mod.get_settings = orig_get_settings
    finally:
        app.dependency_overrides.clear()
