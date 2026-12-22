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
OWNED_OTHER_DOC = "66666666-6666-4666-8666-666666666666"
PRESCRIPTION_DOC = "77777777-7777-4777-8777-777777777777"
RX_PREVIOUS = "88888888-8888-4888-8888-888888888888"
RX_LATEST = "99999999-9999-4999-8999-999999999999"
RX_PENDING = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
RX_OTHER_PROFILE = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
RX_OTHER_USER = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
RX_REJECTED = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"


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
                {"id": "p3", "user_id": USER},
            ],
            "medical_documents": [
                {"id": PREVIOUS, "profile_id": "p1", "file_name": "before.pdf", "document_type": "lab", "report_date": "2025-01-01"},
                {"id": LATEST, "profile_id": "p1", "file_name": "after.pdf", "document_type": "lab", "report_date": "2025-02-01"},
                {"id": OTHER_DOC, "profile_id": "p2", "file_name": "private.pdf", "document_type": "lab", "report_date": "2025-02-01"},
                {"id": OWNED_OTHER_DOC, "profile_id": "p3", "file_name": "other-profile.pdf", "document_type": "lab_report", "report_date": "2025-02-01"},
                {"id": PRESCRIPTION_DOC, "profile_id": "p1", "file_name": "prescription.pdf", "document_type": "prescription", "report_date": "2025-02-01"},
                {"id": RX_PREVIOUS, "profile_id": "p1", "file_name": "before-rx.pdf", "document_type": "prescription", "report_date": "2025-01-01", "extraction_status": "confirmed", "extracted_data": {"verification_status": "confirmed"}},
                {"id": RX_LATEST, "profile_id": "p1", "file_name": "after-rx.pdf", "document_type": "prescription", "report_date": "2025-02-01", "extraction_status": "confirmed", "extracted_data": {"verification_status": "confirmed"}},
                {"id": RX_PENDING, "profile_id": "p1", "file_name": "pending-rx.pdf", "document_type": "prescription", "report_date": "2025-03-01", "extraction_status": "pending_confirmation", "extracted_data": {"verification_status": "pending_user_confirmation"}},
                {"id": RX_REJECTED, "profile_id": "p1", "file_name": "rejected-rx.pdf", "document_type": "prescription", "report_date": "2025-04-01", "extraction_status": "pending_confirmation", "extracted_data": {"verification_status": "rejected"}},
                {"id": RX_OTHER_PROFILE, "profile_id": "p3", "file_name": "other-profile-rx.pdf", "document_type": "prescription", "report_date": "2025-02-01", "extraction_status": "confirmed", "extracted_data": {"verification_status": "confirmed"}},
                {"id": RX_OTHER_USER, "profile_id": "p2", "file_name": "private-rx.pdf", "document_type": "prescription", "report_date": "2025-02-01", "extraction_status": "confirmed", "extracted_data": {"verification_status": "confirmed"}},
            ],
            "health_records": [
                {"id": "r1", "document_id": PREVIOUS, "test_name": "Glucose", "value": "80", "unit": "mg / dL", "reference_min": 70, "reference_max": 99, "verified": True},
                {"id": "r2", "document_id": LATEST, "test_name": "glucose", "value": 100, "unit": "mg/dL", "reference_min": 72, "reference_max": 105, "verified": True},
                {"id": "r3", "document_id": PREVIOUS, "test_name": "Sodium", "value": 140, "unit": "mmol/L", "verified": True},
                {"id": "r4", "document_id": LATEST, "test_name": "Sodium", "value": 142, "unit": "mg/L", "verified": True},
                {"id": "r5", "document_id": PREVIOUS, "test_name": "Potassium", "value": 4, "unit": "mmol/L", "verified": True},
                {"id": "r6", "document_id": LATEST, "test_name": "Potassium", "value": 5, "unit": "mmol/L", "verified": True},
                {"id": "r7", "document_id": LATEST, "test_name": "Potassium", "value": 6, "unit": "mmol/L", "verified": True},
                {"id": "r8", "document_id": PREVIOUS, "test_name": "Hidden", "value": 1, "unit": "x", "verified": False},
                {"id": "r9", "document_id": OTHER_DOC, "test_name": "Other user's value", "value": 999, "unit": "x", "verified": True},
            ],
            "prescription_items": [
                {"id": "rx1", "document_id": RX_PREVIOUS, "medicine_name": "Medicine A", "dosage": "5 mg", "frequency": "once daily", "duration": "30 days", "instructions": "with food", "verified": True},
                {"id": "rx2", "document_id": RX_LATEST, "medicine_name": "medicine a", "dosage": "10 mg", "frequency": "once daily", "duration": "30 days", "instructions": None, "verified": True},
                {"id": "rx3", "document_id": RX_PREVIOUS, "medicine_name": "Old Medicine", "dosage": "1 tablet", "frequency": None, "duration": None, "instructions": None, "verified": True},
                {"id": "rx4", "document_id": RX_LATEST, "medicine_name": "New Medicine", "dosage": None, "frequency": "twice daily", "duration": None, "instructions": None, "verified": True},
                {"id": "rx5", "document_id": RX_LATEST, "medicine_name": "Unverified Medicine", "verified": False},
                {"id": "rx6", "document_id": RX_OTHER_PROFILE, "medicine_name": "Other profile medicine", "verified": True},
                {"id": "rx7", "document_id": RX_OTHER_USER, "medicine_name": "Private medicine", "verified": True},
                {"id": "rx8", "document_id": RX_REJECTED, "medicine_name": "Rejected medicine", "verified": True},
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

    def test_cross_profile_documents_owned_by_same_user_are_rejected(self):
        response = self.client.get(self.compare_url(PREVIOUS, OWNED_OTHER_DOC))
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "Both documents must belong to the same health profile")

    def test_cross_user_document_is_hidden(self):
        response = self.client.get(self.compare_url(PREVIOUS, OTHER_DOC))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Document not found")

    def test_prescription_document_is_not_eligible(self):
        response = self.client.get(self.compare_url(PREVIOUS, PRESCRIPTION_DOC))
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "Only laboratory reports can be compared")

    def test_confirmed_prescription_comparison_reports_documented_changes(self):
        response = self.client.get(
            f"/api/v1/comparison/prescriptions/compare?previous_document_id={RX_PREVIOUS}&latest_document_id={RX_LATEST}"
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["previous_prescription"]["file_name"], "before-rx.pdf")
        self.assertEqual(body["latest_prescription"]["report_date"], "2025-02-01")
        by_name = {row["medicine_name"].casefold(): row for row in body["comparisons"]}
        self.assertEqual(by_name["medicine a"]["status"], "changed")
        self.assertEqual(by_name["medicine a"]["field_changes"], [
            {"field": "dosage", "previous": "5 mg", "latest": "10 mg"},
        ])
        self.assertEqual(by_name["old medicine"]["status"], "discontinued")
        self.assertEqual(by_name["new medicine"]["status"], "added")
        self.assertNotIn("unverified medicine", by_name)

    def test_prescription_comparison_rejects_pending_and_cross_profile_documents(self):
        base = "/api/v1/comparison/prescriptions/compare?previous_document_id={}"
        pending = self.client.get(base.format(RX_PREVIOUS) + f"&latest_document_id={RX_PENDING}")
        self.assertEqual(pending.status_code, 422)
        cross_profile = self.client.get(base.format(RX_PREVIOUS) + f"&latest_document_id={RX_OTHER_PROFILE}")
        self.assertEqual(cross_profile.status_code, 422)

    def test_prescription_comparison_hides_other_users_documents(self):
        response = self.client.get(
            f"/api/v1/comparison/prescriptions/compare?previous_document_id={RX_PREVIOUS}&latest_document_id={RX_OTHER_USER}"
        )
        self.assertEqual(response.status_code, 404)

    def test_prescription_comparison_rejects_reverse_date_order(self):
        response = self.client.get(
            f"/api/v1/comparison/prescriptions/compare?previous_document_id={RX_LATEST}&latest_document_id={RX_PREVIOUS}"
        )
        self.assertEqual(response.status_code, 422)

    def test_confirmed_prescription_list_is_owned_and_empty_when_no_items(self):
        response = self.client.get("/api/v1/comparison/prescriptions")
        self.assertEqual(response.status_code, 200)
        body = response.json()["prescriptions"]
        self.assertEqual({row["id"] for row in body},{RX_PREVIOUS, RX_LATEST, RX_OTHER_PROFILE},)
        self.assertNotIn("private-rx.pdf", {row["file_name"] for row in body},)
        self.db.tables["prescription_items"] = []
        self.assertEqual(self.client.get("/api/v1/comparison/prescriptions").json(), {"prescriptions": []})

    def test_prescription_comparison_requires_authentication(self):
        app.dependency_overrides.pop(get_authenticated_user)
        response = self.client.get("/api/v1/comparison/prescriptions")
        self.assertEqual(response.status_code, 401)

    def test_abbreviations_match_conservatively(self):
        self.db.tables["health_records"] = [
            {"id": "hb1", "document_id": PREVIOUS, "test_name": "Hb", "value": 11.2, "unit": "g/dL", "verified": True},
            {"id": "hb2", "document_id": LATEST, "test_name": "Hemoglobin", "value": 12.1, "unit": "g/dL", "verified": True},
        ]
        row = self.client.get(self.compare_url()).json()["comparisons"][0]
        self.assertEqual(row["kind"], "matched")
        self.assertAlmostEqual(row["difference"], 0.9)
        self.assertEqual(row["previous_report_date"], "2025-01-01")
        self.assertEqual(row["previous_document_id"], PREVIOUS)
        self.assertIn("increase of", row["explanation"])

    def test_common_cell_count_abbreviations_match(self):
        for before_name, after_name in (("RBC", "Red Blood Cell Count"), ("WBC", "White Blood Cell Count")):
            with self.subTest(before_name=before_name):
                self.db.tables["health_records"] = [
                    {"id": "a", "document_id": PREVIOUS, "test_name": before_name, "value": 5, "unit": "10^6/uL", "verified": True},
                    {"id": "b", "document_id": LATEST, "test_name": after_name, "value": 6, "unit": "10^6/uL", "verified": True},
                ]
                row = self.client.get(self.compare_url()).json()["comparisons"][0]
                self.assertEqual(row["kind"], "matched")
                self.assertEqual(row["difference"], 1)

    def test_ambiguous_alias_collisions_are_not_compared(self):
        self.db.tables["health_records"] = [
            {"id": "hb1", "document_id": PREVIOUS, "test_name": "Hb", "value": 11.2, "unit": "g/dL", "verified": True},
            {"id": "hb2", "document_id": PREVIOUS, "test_name": "Hemoglobin", "value": 11.3, "unit": "g/dL", "verified": True},
            {"id": "hb3", "document_id": LATEST, "test_name": "Hemoglobin", "value": 12.1, "unit": "g/dL", "verified": True},
        ]
        row = self.client.get(self.compare_url()).json()["comparisons"][0]
        self.assertEqual(row["kind"], "ambiguous")
        self.assertIsNone(row["explanation"])

    def test_missing_numeric_value_has_warning_and_no_explanation(self):
        self.db.tables["health_records"] = [
            {"id": "v1", "document_id": PREVIOUS, "test_name": "Hb", "value": None, "unit": "g/dL", "verified": True},
            {"id": "v2", "document_id": LATEST, "test_name": "Hemoglobin", "value": 12.1, "unit": "g/dL", "verified": True},
        ]
        row = self.client.get(self.compare_url()).json()["comparisons"][0]
        self.assertIsNone(row["difference"])
        self.assertIsNone(row["explanation"])
        self.assertTrue(row["warnings"])

    def test_missing_report_date_is_rejected(self):
        self.db.tables["medical_documents"][0]["report_date"] = None
        response = self.client.get(self.compare_url())
        self.assertEqual(response.status_code, 422)

    def test_invalid_report_date_is_rejected(self):
        self.db.tables["medical_documents"][0]["report_date"] = "2025-99-44"
        response = self.client.get(self.compare_url())
        self.assertEqual(response.status_code, 422)

    def test_reference_ranges_from_both_reports_are_returned(self):
        row = next(row for row in self.client.get(self.compare_url()).json()["comparisons"] if row["test_name"] == "Glucose")
        self.assertEqual(row["previous"][0]["reference_min"], 70)
        self.assertEqual(row["latest"][0]["reference_max"], 105)
        self.assertTrue(row["present_in_both"])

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

    def test_distinct_reports_with_same_report_date_can_be_compared(self):
        self.db.tables["medical_documents"][1]["report_date"] = "2025-01-01"
        response = self.client.get(self.compare_url())
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["previous_document"]["report_date"], "2025-01-01")
        self.assertEqual(body["latest_document"]["report_date"], "2025-01-01")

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

    def test_decreased_unchanged_and_single_report_components(self):
        self.db.tables["health_records"] = [
            {"id": "d1", "document_id": PREVIOUS, "test_name": "Cholesterol", "value": 210, "unit": "mg/dL", "verified": True},
            {"id": "d2", "document_id": LATEST, "test_name": "Cholesterol", "value": 180, "unit": "mg/dL", "verified": True},
            {"id": "u1", "document_id": PREVIOUS, "test_name": "Calcium", "value": 9.4, "unit": "mg/dL", "verified": True},
            {"id": "u2", "document_id": LATEST, "test_name": "Calcium", "value": 9.4, "unit": "mg/dL", "verified": True},
            {"id": "p1", "document_id": PREVIOUS, "test_name": "Vitamin D", "value": 24, "unit": "ng/mL", "verified": True},
            {"id": "l1", "document_id": LATEST, "test_name": "Ferritin", "value": 55, "unit": "ng/mL", "verified": True},
        ]
        rows = {row["test_name"]: row for row in self.client.get(self.compare_url()).json()["comparisons"]}
        self.assertEqual(rows["Cholesterol"]["kind"], "matched")
        self.assertEqual(rows["Cholesterol"]["difference"], -30)
        self.assertEqual(rows["Calcium"]["kind"], "matched")
        self.assertEqual(rows["Calcium"]["difference"], 0)
        self.assertEqual(rows["Vitamin D"]["kind"], "previous_only")
        self.assertEqual(rows["Vitamin D"]["latest"], [])
        self.assertIsNone(rows["Vitamin D"]["difference"])
        self.assertEqual(rows["Ferritin"]["kind"], "latest_only")
        self.assertEqual(rows["Ferritin"]["previous"], [])
        self.assertIsNone(rows["Ferritin"]["difference"])

    def test_neutrophils_and_neutrophil_percentage_match_conservatively(self):
        self.db.tables["health_records"] = [
            {"id": "n1", "document_id": PREVIOUS, "test_name": "Neutrophils", "value": 58, "unit": "%", "verified": True},
            {"id": "n2", "document_id": LATEST, "test_name": "Neutrophil Percentage", "value": 62, "unit": "%", "verified": True},
            {"id": "anc1", "document_id": PREVIOUS, "test_name": "Absolute Neutrophil Count", "value": 3.5, "unit": "10^3/uL", "verified": True},
        ]
        rows = {row["test_name"]: row for row in self.client.get(self.compare_url()).json()["comparisons"]}
        self.assertEqual(rows["Neutrophils"]["kind"], "matched")
        self.assertEqual(rows["Neutrophils"]["difference"], 4)
        self.assertEqual(rows["Absolute Neutrophil Count"]["kind"], "previous_only")

    def test_eligible_reports_month_range_filtering_chronology_and_validation(self):
        third_doc = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
        undated_doc = "ffffffff-ffff-4fff-8fff-ffffffffffff"
        outside_doc = "12121212-1212-4121-8121-121212121212"
        p1_uuid = "aaaaaaaa-1111-4111-8111-111111111111"
        p1_doc = "bbbbbbbb-1111-4111-8111-111111111111"

        self.db.tables["health_profiles"][0]["full_name"] = "Sethukamal"
        self.db.tables["health_profiles"][2]["full_name"] = "Family Member"
        self.db.tables["health_profiles"].append({"id": p1_uuid, "user_id": USER, "full_name": "Sethukamal"})
        self.db.tables["medical_documents"].extend(
            [
                {
                    "id": third_doc,
                    "profile_id": "p1",
                    "file_name": "march.pdf",
                    "document_type": "lab_report",
                    "report_date": "2025-03-15",
                    "extracted_data": {"provider_name": "Bioline Laboratory", "report_category": "CBC"},
                },
                {
                    "id": p1_doc,
                    "profile_id": p1_uuid,
                    "file_name": "scoped.pdf",
                    "document_type": "lab_report",
                    "report_date": "2025-02-20",
                    "extracted_data": {"provider_name": "Bioline Laboratory", "report_category": "CBC"},
                },
                {
                    "id": undated_doc,
                    "profile_id": "p1",
                    "file_name": "undated.pdf",
                    "document_type": "lab_report",
                    "report_date": None,
                    "created_at": "2025-02-10T00:00:00Z",
                },
                {
                    "id": outside_doc,
                    "profile_id": "p1",
                    "file_name": "june.pdf",
                    "document_type": "lab_report",
                    "report_date": "2025-06-20",
                },
            ]
        )
        self.db.tables["health_records"].extend(
            [
                {"id": "r-third", "document_id": third_doc, "test_name": "Glucose", "value": 95, "unit": "mg/dL", "verified": True},
                {"id": "r-p1-doc", "document_id": p1_doc, "test_name": "Glucose", "value": 91, "unit": "mg/dL", "verified": True},
                {"id": "r-undated", "document_id": undated_doc, "test_name": "Glucose", "value": 92, "unit": "mg/dL", "verified": True},
                {"id": "r-outside", "document_id": outside_doc, "test_name": "Glucose", "value": 105, "unit": "mg/dL", "verified": True},
                {"id": "r-other-prof", "document_id": OWNED_OTHER_DOC, "test_name": "Glucose", "value": 88, "unit": "mg/dL", "verified": True},
            ]
        )

        # Range covering Jan-Mar 2025 includes oldest->newest, excludes undated & June & prescriptions
        res = self.client.get("/api/v1/comparison/reports?from_month=2025-01&to_month=2025-03")
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual([r["id"] for r in body["reports"]], [PREVIOUS, LATEST, OWNED_OTHER_DOC, p1_doc, third_doc])
        self.assertEqual(body["excluded_missing_date_count"], 1)
        self.assertEqual(body["reports"][0]["patient_name"], "Sethukamal")
        self.assertEqual(body["reports"][4]["display_name"], "Sethukamal – Bioline Laboratory – CBC")

        # Profile filter scopes strictly to one health profile UUID
        scoped_res = self.client.get(f"/api/v1/comparison/reports?from_month=2025-01&to_month=2025-03&profile_id={p1_uuid}")
        self.assertEqual(scoped_res.status_code, 200, scoped_res.text)
        self.assertEqual([r["id"] for r in scoped_res.json()["reports"]], [p1_doc])

        # Empty period returns empty list cleanly
        empty_range = self.client.get("/api/v1/comparison/reports?from_month=2026-01&to_month=2026-03")
        self.assertEqual(empty_range.status_code, 200)
        self.assertEqual(empty_range.json()["reports"], [])
        self.assertEqual(empty_range.json()["count"], 0)
        self.assertEqual(empty_range.json()["excluded_missing_date_count"], 1)

        # Invalid month range and incompatible prescription type are rejected with 422
        self.assertEqual(
            self.client.get("/api/v1/comparison/reports?from_month=2025-05&to_month=2025-02").status_code,
            422,
        )
        self.assertEqual(
            self.client.get("/api/v1/comparison/reports?from_month=2025-13").status_code,
            422,
        )
        self.assertEqual(
            self.client.get("/api/v1/comparison/reports?document_type=prescription").status_code,
            422,
        )


if __name__ == "__main__":
    unittest.main()
