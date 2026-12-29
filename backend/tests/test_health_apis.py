import unittest
from datetime import date, timedelta

from fastapi.testclient import TestClient

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app
from backend.services.health_timeline_service import HealthTimelineService, ID_BATCH_SIZE
from backend.services.health_trends_service import HealthTrendsService

USER_ID = "11111111-1111-4111-8111-111111111111"
OTHER_USER_ID = "22222222-2222-4222-8222-222222222222"


class Response:
    def __init__(self, data, count):
        self.data = data
        self.count = count


class Query:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.filters = []
        self.start, self.end = 0, 999

    def select(self, _fields, count=None):
        self.exact_count = count == "exact"
        return self

    def eq(self, key, value):
        self.filters.append(("eq", key, value))
        return self

    def in_(self, key, values):
        values = list(values)
        self.db.in_sizes.append(len(values))
        self.filters.append(("in", key, values))
        return self

    def gte(self, key, value):
        self.filters.append(("gte", key, value))
        return self

    def lte(self, key, value):
        self.filters.append(("lte", key, value))
        return self

    def range(self, start, end):
        self.start, self.end = start, end
        self.db.page_ranges.append((self.table, start, end))
        return self

    def execute(self):
        rows = list(self.db.tables[self.table])
        for operation, key, value in self.filters:
            if operation == "eq":
                rows = [row for row in rows if row.get(key) == value]
            elif operation == "in":
                rows = [row for row in rows if row.get(key) in value]
            elif operation == "gte":
                rows = [row for row in rows if row.get(key) is not None and row[key] >= value]
            elif operation == "lte":
                rows = [row for row in rows if row.get(key) is not None and row[key] <= value]
        count = len(rows)
        return Response(
            rows[self.start : self.end + 1],
            count if self.exact_count and not self.db.missing_count else None,
        )


class FakeSupabase:
    def __init__(self, profile_count=2, documents_per_profile=2, records_per_document=2):
        self.in_sizes = []
        self.page_ranges = []
        self.missing_count = False
        self.tables = {"health_profiles": [], "medical_documents": [], "health_records": []}
        base = date(2020, 1, 1)
        for profile_index in range(profile_count):
            profile_id = f"p{profile_index}"
            owner = OTHER_USER_ID if profile_count > 1 and profile_index == profile_count - 1 else USER_ID
            self.tables["health_profiles"].append({"id": profile_id, "user_id": owner})
            for document_index in range(documents_per_profile):
                doc_id = f"d{profile_index}-{document_index}"
                report_date = (base + timedelta(days=profile_index * documents_per_profile + document_index)).isoformat()
                self.tables["medical_documents"].append({
                    "id": doc_id, "profile_id": profile_id, "document_type": "lab",
                    "file_name": f"{doc_id}.pdf", "storage_path": f"private/{doc_id}",
                    "report_date": report_date, "extraction_status": "complete",
                })
                for record_index in range(records_per_document):
                    self.tables["health_records"].append({
                        "id": f"r{profile_index}-{document_index}-{record_index}",
                        "document_id": doc_id,
                        "test_name": "Glucose" if record_index % 2 == 0 else "Sodium",
                        "value": 80 + record_index,
                        "unit": "mg/dL" if record_index % 2 == 0 else "mmol/L",
                        "reference_min": 70, "reference_max": 100, "status": "normal",
                        "verified": records_per_document == 1 or record_index != records_per_document - 1,
                        # Deliberately unrelated to report chronology.
                        "created_at": (base + timedelta(days=9999 - len(self.tables["health_records"]))).isoformat(),
                    })

    def table(self, name):
        return Query(self, name)


class HealthEndpointTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeSupabase()
        app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER_ID}
        app.dependency_overrides[get_current_user_supabase_client] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_records_verified_only_and_cross_user_isolated(self):
        response = self.client.get("/api/v1/records")
        self.assertEqual(response.status_code, 200)
        records = response.json()["records"]
        self.assertTrue(records)
        self.assertTrue(all(record["verified"] for record in records))
        self.assertTrue(all(not record["id"].startswith("r1-") for record in records))
        self.assertTrue(all(record["source_document"]["document_type"] == "lab" for record in records))

    def test_records_order_by_report_date_not_created_at(self):
        records = self.client.get("/api/v1/records").json()["records"]
        dates = [record["report_date"] for record in records]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertLess(records[0]["created_at"], records[-1]["created_at"])

    def test_records_empty_profiles_and_documents(self):
        self.db.tables["health_profiles"] = []
        response = self.client.get("/api/v1/records")
        self.assertEqual(response.json()["records"], [])
        self.assertEqual(response.json()["pagination"]["total"], 0)
        self.db.tables["health_profiles"] = [{"id": "p", "user_id": USER_ID}]
        self.db.tables["medical_documents"] = []
        self.assertEqual(self.client.get("/api/v1/records").json()["records"], [])

    def test_records_pagination_boundaries(self):
        first = self.client.get("/api/v1/records?limit=1&offset=0").json()
        second = self.client.get("/api/v1/records?limit=1&offset=1").json()
        beyond = self.client.get("/api/v1/records?limit=1&offset=999").json()
        self.assertEqual(first["count"], 1)
        self.assertNotEqual(first["records"][0]["id"], second["records"][0]["id"])
        self.assertTrue(first["pagination"]["has_more"])
        self.assertEqual(beyond["records"], [])
        self.assertFalse(beyond["pagination"]["has_more"])
        self.assertEqual(self.client.get("/api/v1/records?limit=0").status_code, 422)

    def test_records_multiple_profiles_documents_and_batches(self):
        db = FakeSupabase(profile_count=ID_BATCH_SIZE + 2, documents_per_profile=2)
        records, total = HealthTimelineService.get_verified_records(db, USER_ID, limit=100, offset=0)
        self.assertEqual(len(records), 100)
        self.assertGreater(total, 100)
        self.assertLessEqual(max(db.in_sizes), ID_BATCH_SIZE)
        self.assertGreater(len([size for size in db.in_sizes if size]), 2)
        self.assertGreater(len(db.page_ranges), 3)

    def test_records_large_document_sets_are_paged_without_truncation(self):
        db = FakeSupabase(profile_count=1, documents_per_profile=520, records_per_document=1)
        records, total = HealthTimelineService.get_verified_records(db, USER_ID, limit=100, offset=0)
        self.assertEqual(total, 520)
        self.assertEqual(len(records), 100)
        self.assertTrue(any(table == "medical_documents" and start == 500 for table, start, _ in db.page_ranges))

    def test_records_authentication_failure(self):
        app.dependency_overrides.pop(get_authenticated_user)
        response = self.client.get("/api/v1/records")
        self.assertEqual(response.status_code, 401)

    def test_trends_verified_isolated_and_numeric_only(self):
        response = self.client.get("/api/v1/trends?test_name=Glucose")
        self.assertEqual(response.status_code, 200)
        readings = response.json()["readings"]
        self.assertTrue(all(reading["value"] == float(reading["value"]) for reading in readings))
        self.assertTrue(all(reading["source_document_name"].startswith("d0-") for reading in readings))
        self.assertTrue(all(reading["test_name"] == "Glucose" for reading in readings))
        self.assertTrue(all(reading["document_type"] == "lab" for reading in readings))

    def test_trends_missing_document_type_is_null(self):
        self.db.tables["medical_documents"][0].pop("document_type")
        result = self.client.get("/api/v1/trends?test_name=Glucose").json()
        first_report = next(reading for reading in result["readings"] if reading["report_date"] == "2020-01-01")
        self.assertIsNone(first_report["document_type"])
        self.assertEqual(first_report["source_document_name"], "d0-0.pdf")

    def test_trends_date_boundaries_and_chronological_order(self):
        result = self.client.get("/api/v1/trends?test_name=Glucose&start_date=2020-01-02&end_date=2020-01-03").json()
        dates = [reading["report_date"] for reading in result["readings"]]
        self.assertEqual(dates, sorted(dates))
        self.assertTrue(all("2020-01-02" <= value <= "2020-01-03" for value in dates))
        self.assertEqual(self.client.get("/api/v1/trends?test_name=Glucose&start_date=2020-02-01&end_date=2020-01-01").status_code, 422)

    def test_trends_unit_grouping_and_pagination(self):
        result = self.client.get("/api/v1/trends?test_name=Glucose&limit=1&offset=0").json()
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["unit_series"][0]["unit"], "mg/dL")
        self.assertTrue(result["pagination"]["has_more"])
        self.assertEqual(self.client.get("/api/v1/trends?test_name=Glucose&limit=1&offset=999").json()["readings"], [])

    def test_trends_empty_results_and_authentication_failure(self):
        self.db.tables["health_records"] = []
        self.assertEqual(self.client.get("/api/v1/trends?test_name=Glucose").json()["readings"], [])
        app.dependency_overrides.pop(get_authenticated_user)
        self.assertEqual(self.client.get("/api/v1/trends?test_name=Glucose").status_code, 401)

    def test_trends_missing_exact_count_fails_closed(self):
        self.db.missing_count = True
        response = self.client.get("/api/v1/trends?test_name=Glucose")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["detail"], "Unable to retrieve health trend readings")

    def test_trends_batches_profiles_and_document_ids(self):
        db = FakeSupabase(profile_count=ID_BATCH_SIZE + 2, documents_per_profile=2, records_per_document=2)
        result = HealthTrendsService.get_trend(db, USER_ID, "Glucose", limit=100, offset=0)
        self.assertEqual(result["count"], 100)
        self.assertLessEqual(max(db.in_sizes), ID_BATCH_SIZE)
        self.assertGreater(len(db.in_sizes), 2)


if __name__ == "__main__":
    unittest.main()
