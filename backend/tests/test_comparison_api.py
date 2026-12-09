import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app

USER = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
PREVIOUS = "33333333-3333-4333-8333-333333333333"
LATEST = "44444444-4444-4444-8444-444444444444"
OTHER_DOC = "55555555-5555-4555-8555-555555555555"


class Response:
    def __init__(self, data, count):
        self.data, self.count = data, count


class Query:
    def __init__(self, db, table):
        self.db, self.table, self.filters = db, table, []
        self.start, self.end = 0, 999
        self.count_requested = False

    def select(self, _fields, count=None):
        self.count_requested = count == "exact"
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def in_(self, key, values):
        values = list(values)
        self.db.in_sizes.append(len(values))
        self.filters.append((key, values))
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        return self

    def execute(self):
        rows = list(self.db.tables[self.table])
        for key, value in self.filters:
            rows = [row for row in rows if row.get(key) in value] if isinstance(value, list) else [row for row in rows if row.get(key) == value]
        return Response(rows[self.start : self.end + 1], len(rows) if self.count_requested else None)


class FakeSupabase:
    def __init__(self):
        self.in_sizes = []
        self.tables = {
            "health_profiles": [
                {"id": "p1", "user_id": USER},
                {"id": "p2", "user_id": OTHER},
            ],
            "medical_documents": [
                {"id": PREVIOUS, "profile_id": "p1", "file_name": "before.pdf", "document_type": "lab", "report_date": "2025-01-01"},
                {"id": LATEST, "profile_id": "p1", "file_name": "after.pdf", "document_type": "lab", "report_date": "2025-02-01"},
                {"id": OTHER_DOC, "profile_id": "p2", "file_name": "private.pdf", "document_type": "lab", "report_date": "2025-02-01"},
            ],
            "health_records": [
                {"id": "r1", "document_id": PREVIOUS, "test_name": "Glucose", "value": "80", "unit": "mg / dL", "verified": True},
                {"id": "r2", "document_id": LATEST, "test_name": "glucose", "value": 100, "unit": "mg/dL", "verified": True},
                {"id": "r3", "document_id": PREVIOUS, "test_name": "Sodium", "value": 140, "unit": "mmol/L", "verified": True},
                {"id": "r4", "document_id": LATEST, "test_name": "Sodium", "value": 142, "unit": "mg/L", "verified": True},
                {"id": "r5", "document_id": PREVIOUS, "test_name": "Potassium", "value": 4, "unit": "mmol/L", "verified": True},
                {"id": "r6", "document_id": LATEST, "test_name": "Potassium", "value": 5, "unit": "mmol/L", "verified": True},
                {"id": "r7", "document_id": LATEST, "test_name": "Potassium", "value": 6, "unit": "mmol/L", "verified": True},
                {"id": "r8", "document_id": PREVIOUS, "test_name": "Hidden", "value": 1, "unit": "x", "verified": False},
                {"id": "r9", "document_id": OTHER_DOC, "test_name": "Other user's value", "value": 999, "unit": "x", "verified": True},
            ],
        }

    def table(self, name):
        return Query(self, name)


class ReportComparisonEndpointTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeSupabase()
        app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER}
        app.dependency_overrides[get_current_user_supabase_client] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def compare_url(self, previous=PREVIOUS, latest=LATEST):
        return f"/api/v1/comparison?previous_document_id={previous}&latest_document_id={latest}"

    def test_comparison_matches_names_units_and_reports_differences(self):
        response = self.client.get(self.compare_url())
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["previous_document"]["file_name"], "before.pdf")
        self.assertEqual(body["latest_document"]["document_type"], "lab")
        glucose = next(row for row in body["comparisons"] if row["test_name"] == "Glucose")
        self.assertEqual(glucose["kind"], "matched")
        self.assertEqual(glucose["difference"], 20)
        self.assertEqual(glucose["percentage_change"], 25)
        self.assertEqual(glucose["previous"][0]["unit"], "mg / dL")

    def test_incompatible_units_are_not_calculated(self):
        body = self.client.get(self.compare_url()).json()
        sodium = next(row for row in body["comparisons"] if row["test_name"] == "Sodium")
        self.assertEqual(sodium["kind"], "unit_mismatch")
        self.assertIsNone(sodium["difference"])
        self.assertIsNone(sodium["percentage_change"])

    def test_ambiguous_matches_are_not_calculated(self):
        body = self.client.get(self.compare_url()).json()
        potassium = next(row for row in body["comparisons"] if row["test_name"] == "Potassium")
        self.assertEqual(potassium["kind"], "ambiguous")
        self.assertIsNone(potassium["difference"])
        self.assertIsNone(potassium["percentage_change"])

    def test_unverified_and_other_user_records_are_excluded(self):
        body = self.client.get(self.compare_url()).json()
        names = {row["test_name"] for row in body["comparisons"]}
        self.assertNotIn("Hidden", names)
        self.assertNotIn("Other user's value", names)

    def test_missing_verified_records_returns_empty_comparison(self):
        self.db.tables["health_records"] = []
        response = self.client.get(self.compare_url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["comparisons"], [])

    def test_invalid_or_unowned_document_ids_are_hidden(self):
        for missing_id in (str(uuid4()), OTHER_DOC):
            response = self.client.get(self.compare_url(latest=missing_id))
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json()["detail"], "Document not found")

    def test_same_or_reverse_chronology_document_selection_is_rejected(self):
        self.assertEqual(self.client.get(self.compare_url(PREVIOUS, PREVIOUS)).status_code, 422)
        self.db.tables["medical_documents"][0]["report_date"] = "2025-03-01"
        self.assertEqual(self.client.get(self.compare_url()).status_code, 422)

    def test_comparison_authentication_failure(self):
        app.dependency_overrides.pop(get_authenticated_user)
        self.assertEqual(self.client.get(self.compare_url()).status_code, 401)

    def test_zero_previous_value_has_no_percentage_change(self):
        self.db.tables["health_records"] = [
            {"id": "z1", "document_id": PREVIOUS, "test_name": "Count", "value": 0, "unit": "x", "verified": True},
            {"id": "z2", "document_id": LATEST, "test_name": "Count", "value": 5, "unit": "x", "verified": True},
        ]
        row = self.client.get(self.compare_url()).json()["comparisons"][0]
        self.assertEqual(row["difference"], 5)
        self.assertIsNone(row["percentage_change"])


if __name__ == "__main__":
    unittest.main()
