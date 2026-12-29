import unittest

from fastapi.testclient import TestClient

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app
from backend.tests.test_health_apis import FakeSupabase, USER_ID


class DashboardEndpointTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeSupabase()
        app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER_ID}
        app.dependency_overrides[get_current_user_supabase_client] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_summary_is_user_scoped_and_verified_only(self):
        response = self.client.get("/api/v1/dashboard/summary")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total_verified_records"], 2)
        self.assertEqual(body["total_medical_documents"], 2)
        self.assertEqual(body["latest_report_date"], "2020-01-02")
        self.assertEqual(len(body["recent_verified_records"]), 2)
        self.assertTrue(all(record["verified"] for record in body["recent_verified_records"]))
        self.assertTrue(all(not record["id"].startswith("r1-") for record in body["recent_verified_records"]))
        recent = body["recent_verified_records"][0]
        self.assertEqual(recent["source_document"]["file_name"], "d0-1.pdf")
        self.assertEqual(recent["source_document"]["document_type"], "lab")
        self.assertEqual(recent["report_date"], "2020-01-02")
        self.assertEqual(body["counts_by_status"], {"normal": 2})

    def test_empty_profiles_and_no_records_are_graceful(self):
        self.db.tables["health_profiles"] = []
        self.assertEqual(self.client.get("/api/v1/dashboard/summary").json(), {
            "total_verified_records": 0,
            "total_medical_documents": 0,
            "latest_report_date": None,
            "recent_verified_records": [],
            "counts_by_status": {},
        })
        self.db.tables["health_profiles"] = [{"id": "p0", "user_id": USER_ID}]
        self.db.tables["medical_documents"] = []
        self.assertEqual(self.client.get("/api/v1/dashboard/summary").json()["total_medical_documents"], 0)
        self.db.tables["medical_documents"] = [{"id": "d", "profile_id": "p0", "file_name": "empty.pdf", "document_type": "lab", "report_date": None}]
        self.db.tables["health_records"] = []
        empty_records = self.client.get("/api/v1/dashboard/summary").json()
        self.assertEqual(empty_records["total_medical_documents"], 1)
        self.assertEqual(empty_records["total_verified_records"], 0)

    def test_recent_limit_and_large_profile_document_pagination(self):
        self.db = FakeSupabase(profile_count=1, documents_per_profile=520, records_per_document=1)
        app.dependency_overrides[get_current_user_supabase_client] = lambda: self.db
        response = self.client.get("/api/v1/dashboard/summary?recent_limit=7")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total_medical_documents"], 520)
        self.assertEqual(body["total_verified_records"], 520)
        self.assertEqual(len(body["recent_verified_records"]), 7)
        self.assertTrue(any(table == "medical_documents" and start == 500 for table, start, _ in self.db.page_ranges))
        self.assertLessEqual(max(self.db.in_sizes), 100)

    def test_authentication_failure(self):
        app.dependency_overrides.pop(get_authenticated_user)
        self.assertEqual(self.client.get("/api/v1/dashboard/summary").status_code, 401)

    def test_profile_filter_scopes_summary_and_rejects_unowned_profile(self):
        from uuid import uuid4

        p_a = str(uuid4())
        p_b = str(uuid4())
        p_other = str(uuid4())
        self.db.tables["health_profiles"] = [
            {"id": p_a, "user_id": USER_ID},
            {"id": p_b, "user_id": USER_ID},
            {"id": p_other, "user_id": "99999999-9999-4999-8999-999999999999"},
        ]
        self.db.tables["medical_documents"] = [
            {"id": "d_a1", "profile_id": p_a, "file_name": "a1.pdf", "document_type": "lab", "report_date": "2022-01-01"},
            {"id": "d_a2", "profile_id": p_a, "file_name": "a2.pdf", "document_type": "lab", "report_date": "2022-02-01"},
            {"id": "d_b1", "profile_id": p_b, "file_name": "b1.pdf", "document_type": "lab", "report_date": "2022-03-01"},
        ]
        self.db.tables["health_records"] = [
            {"id": "r_a1", "document_id": "d_a1", "test_name": "Glucose", "value": 90, "unit": "mg/dL", "verified": True},
        ]

        res_pa = self.client.get(f"/api/v1/dashboard/summary?profile_id={p_a}")
        self.assertEqual(res_pa.status_code, 200)
        self.assertEqual(res_pa.json()["total_medical_documents"], 2)
        self.assertEqual(res_pa.json()["total_verified_records"], 1)

        res_pb = self.client.get(f"/api/v1/dashboard/summary?profile_id={p_b}")
        self.assertEqual(res_pb.status_code, 200)
        self.assertEqual(res_pb.json()["total_medical_documents"], 1)
        self.assertEqual(res_pb.json()["total_verified_records"], 0)

        res_other = self.client.get(f"/api/v1/dashboard/summary?profile_id={p_other}")
        self.assertEqual(res_other.status_code, 404)


if __name__ == "__main__":
    unittest.main()
