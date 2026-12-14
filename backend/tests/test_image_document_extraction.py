
from __future__ import annotations

import io
from types import SimpleNamespace
from uuid import uuid4

import pytest
import pymupdf
from PIL import Image

from backend.dependencies.auth import get_current_user_supabase_client
from backend.main import app
from backend.routes import documents as documents_route
from backend.schemas.documents import (
    ExtractedMedicalFields,
    LabTestResult,
    StructuredExtractionData,
)
from backend.services.document_persistence_service import (
    MAX_UPLOAD_BYTES,
    validate_document,
)
from backend.services.image_extractor import (
    ImageValidationError,
    decode_image,
    extract_text_from_image,
)
from backend.services.pdf_extractor import extract_text_from_pdf


def _make_image_bytes(
    fmt: str,
    *,
    size: tuple[int, int] = (80, 40),
    mode: str = "RGB",
    color: tuple[int, ...] = (255, 255, 255),
    exif_orientation: int | None = None,
) -> bytes:
    buf = io.BytesIO()
    img = Image.new(mode, size, color)
    save_kwargs = {}
    if exif_orientation is not None and fmt == "JPEG":
        exif = Image.Exif()
        exif[0x0112] = exif_orientation
        save_kwargs["exif"] = exif.tobytes()
    img.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


class _FakeOcr:
    def __init__(self, text: str | Exception) -> None:
        self.text = text
        self.inputs = []

    def predict(self, image):
        self.inputs.append(image)
        if isinstance(self.text, Exception):
            raise self.text
        return [SimpleNamespace(json={"res": {"rec_texts": self.text.splitlines()}})]


class _FakeStorageBucket:
    def __init__(self, initial: dict[str, bytes] | None = None) -> None:
        self.uploads: dict[str, tuple[bytes, dict]] = {}
        self.stored: dict[str, bytes] = dict(initial or {})

    def upload(self, path, data, file_options=None):
        self.uploads[path] = (data, file_options or {})
        self.stored[path] = data
        return SimpleNamespace(path=path)

    def download(self, path):
        return self.stored[path]

    def remove(self, paths):
        for p in paths:
            self.stored.pop(p, None)


class _FakeStorage:
    def __init__(self, bucket: _FakeStorageBucket) -> None:
        self.bucket = bucket

    def from_(self, _name):
        return self.bucket


class _FakeTableQuery:
    def __init__(self, rows: list[dict], *, rpc_handler=None) -> None:
        self.rows = rows
        self.filters: list[tuple[str, str]] = []
        self.insert_payload = None
        self.update_payload = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters.append((key, str(value)))
        return self

    def limit(self, _count):
        return self

    def insert(self, payload):
        self.insert_payload = payload
        return self

    def update(self, payload):
        self.update_payload = payload
        return self

    def execute(self):
        if self.insert_payload is not None:
            row = dict(self.insert_payload)
            self.rows.append(row)
            return SimpleNamespace(data=[row])
        matched = [
            row
            for row in self.rows
            if all(str(row.get(k)) == v for k, v in self.filters)
        ]
        if self.update_payload is not None:
            for row in matched:
                row.update(self.update_payload)
        return SimpleNamespace(data=matched)


class _FakeSupabase:
    def __init__(self, user_id: str, profile_id: str) -> None:
        self.bucket = _FakeStorageBucket()
        self.storage = _FakeStorage(self.bucket)
        self.tables = {
            "health_profiles": [{"id": profile_id, "user_id": user_id}],
            "medical_documents": [],
            "health_records": [],
        }
        self.rpc_calls: list[tuple[str, dict]] = []

    def table(self, name):
        return _FakeTableQuery(self.tables[name])

    def rpc(self, name, params):
        self.rpc_calls.append((name, params))
        doc_id = params["p_document_id"]
        records = params["p_records"]
        for doc in self.tables["medical_documents"]:
            if doc["id"] == doc_id:
                doc["extraction_status"] = "confirmed"
        for rec in records:
            self.tables["health_records"].append({**rec, "document_id": doc_id, "verified": True})
        return SimpleNamespace(
            execute=lambda: SimpleNamespace(
                data={"status": "confirmed", "records_inserted": len(records)}
            )
        )


@pytest.mark.parametrize(
    ("filename", "mime", "fmt", "expected_mime", "expected_ext"),
    [
        ("report.jpg", "image/jpeg", "JPEG", "image/jpeg", ".jpg"),
        ("report.jpeg", "image/jpeg", "JPEG", "image/jpeg", ".jpeg"),
        ("report.png", "image/png", "PNG", "image/png", ".png"),
    ],
)
def test_supported_image_documents_are_validated_and_decoded(
    filename, mime, fmt, expected_mime, expected_ext
):
    content = _make_image_bytes(fmt)
    assert validate_document(content, mime, filename) == (expected_mime, expected_ext)

    decoded = decode_image(content, filename)
    assert decoded.shape == (40, 80, 3)
    assert decoded.flags["C_CONTIGUOUS"]


@pytest.mark.parametrize(
    ("filename", "mime", "content"),
    [
        ("report.webp", "image/webp", b"RIFFxxxxWEBP"),
        ("report.txt", "text/plain", b"hello"),
        ("report.jpg", "image/png", b"\xff\xd8\xff\xe0valid-looking"),
        ("report.png", "image/jpeg", b"\x89PNG\r\n\x1a\nvalid-looking"),
        ("report.jpg", "image/jpeg", b"\x89PNG\r\n\x1a\nwrong-sig"),
        ("report.png", "image/png", b"\xff\xd8\xff\xe0wrong-sig"),
        ("report.jpg", None, b"\xff\xd8\xff\xe0no-mime"),
        ("report.jpg", "image/jpeg", b""),
    ],
)
def test_invalid_image_signatures_mimes_and_empty_files_are_rejected(
    filename, mime, content
):
    with pytest.raises(ValueError):
        validate_document(content, mime, filename)


def test_corrupted_images_raise_image_validation_error():
    with pytest.raises(ImageValidationError, match="cannot be read"):
        decode_image(b"\xff\xd8\xff\xe0corrupted-jpeg-data", "bad.jpg")
    with pytest.raises(ImageValidationError, match="cannot be read"):
        decode_image(b"\x89PNG\r\n\x1a\ncorrupted-png-data", "bad.png")


def test_image_exif_orientation_and_rgba_transparency_are_handled():
    # 80x40 image with EXIF orientation 6 (rotate 90/270 -> swaps to 40x80)
    rotated_jpg = _make_image_bytes("JPEG", size=(80, 40), exif_orientation=6)
    decoded_rotated = decode_image(rotated_jpg, "rotated.jpg")
    assert decoded_rotated.shape == (80, 40, 3)

    transparent_png = _make_image_bytes(
        "PNG", size=(30, 20), mode="RGBA", color=(0, 0, 0, 0)
    )
    decoded_png = decode_image(transparent_png, "transparent.png")
    assert decoded_png.shape == (20, 30, 3)
    # Transparent pixels composited onto white background (255, 255, 255)
    assert int(decoded_png[0, 0, 0]) == 255


def test_image_ocr_extraction_returns_compatible_extraction_contract():
    image_bytes = _make_image_bytes("PNG")
    image_array = decode_image(image_bytes, "lab.png")
    fake_ocr = _FakeOcr("Hemoglobin: 13.8 g/dL\nReport Date: 2025-06-15")

    extracted = extract_text_from_image(image_array, "lab.png", engine=fake_ocr)
    assert extracted.filename == "lab.png"
    assert extracted.total_pages == 1
    assert extracted.ocr_required is True
    assert extracted.extraction_status == "completed"
    assert extracted.pages[0].ocr_status == "completed"
    assert "Hemoglobin: 13.8 g/dL" in extracted.pages[0].text

    failing_ocr = _FakeOcr(RuntimeError("ocr crash"))
    failed = extract_text_from_image(image_array, "lab.png", engine=failing_ocr)
    assert failed.extraction_status == "ocr_required"
    assert failed.pages[0].ocr_status == "failed"
    assert failed.pages[0].text == ""


@pytest.mark.parametrize(
    ("filename", "mime", "fmt"),
    [
        ("lab-june.jpg", "image/jpeg", "JPEG"),
        ("lab-june.jpeg", "image/jpeg", "JPEG"),
        ("lab-june.png", "image/png", "PNG"),
    ],
)
def test_extract_structured_accepts_images_and_passes_ocr_text_to_ai(
    authenticated_client, monkeypatch, filename, mime, fmt
):
    image_bytes = _make_image_bytes(fmt)
    captured = {}

    def fake_ocr(image_array, fname):
        assert image_array.ndim == 3
        return extract_text_from_image(
            image_array,
            fname,
            engine=_FakeOcr("Hemoglobin 13.5 g/dL"),
        )

    def fake_ai(pdf_data, doc_type):
        captured["filename"] = pdf_data.filename
        captured["text"] = pdf_data.pages[0].text
        captured["doc_type"] = doc_type
        return StructuredExtractionData(
            filename=pdf_data.filename,
            document_type=doc_type,
            extraction_status="needs_review",
            verification_status="pending_user_confirmation",
            total_pages=1,
            ocr_required=True,
            ocr_required_pages=[1],
            ocr_failed_pages=[],
            extracted_fields=ExtractedMedicalFields(
                lab_results=[
                    LabTestResult(
                        test_name="CBC",
                        parameter="Hemoglobin",
                        result_value="13.5",
                        unit="g/dL",
                        reference_range="12-16",
                        report_date="2025-06-15",
                        evidence_text="Hemoglobin 13.5 g/dL",
                        needs_review=True,
                        review_reason="Verify OCR output",
                    )
                ]
            ),
            warnings=["OCR was used for page(s): 1."],
        )

    monkeypatch.setattr(documents_route, "extract_text_from_image", fake_ocr)
    monkeypatch.setattr(documents_route, "extract_structured_medical_data", fake_ai)

    response = authenticated_client.post(
        "/api/v1/documents/extract-structured",
        data={"document_type": "lab_report"},
        files={"file": (filename, image_bytes, mime)},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["filename"] == filename
    assert body["data"]["total_pages"] == 1
    assert body["data"]["ocr_required"] is True
    assert body["data"]["extracted_fields"]["lab_results"][0]["parameter"] == "Hemoglobin"
    assert captured["text"] == "Hemoglobin 13.5 g/dL"


def test_corrupted_and_oversized_and_bad_signature_images_rejected_by_upload_endpoint(
    authenticated_client,
):
    profile_id = str(uuid4())
    fake_sb = _FakeSupabase("test-user-123", profile_id)
    app.dependency_overrides[get_current_user_supabase_client] = lambda: fake_sb

    # Corrupted JPEG
    res_corrupt = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": profile_id, "document_type": "lab_report"},
        files={"file": ("corrupt.jpg", b"\xff\xd8\xff\xe0not-a-valid-jpeg", "image/jpeg")},
    )
    assert res_corrupt.status_code == 400
    assert "cannot be read" in res_corrupt.json()["detail"].lower()

    # Empty file
    res_empty = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": profile_id, "document_type": "lab_report"},
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert res_empty.status_code == 400

    # Wrong signature
    res_sig = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": profile_id, "document_type": "lab_report"},
        files={"file": ("fake.png", b"\xff\xd8\xff\xe0jpeg-bytes", "image/png")},
    )
    assert res_sig.status_code == 400

    # Oversized (> 10 MB)
    oversized = b"\x89PNG\r\n\x1a\n" + (b"0" * MAX_UPLOAD_BYTES)
    res_large = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": profile_id, "document_type": "lab_report"},
        files={"file": ("huge.png", oversized, "image/png")},
    )
    assert res_large.status_code == 413


def test_full_image_upload_review_date_save_and_confirmation_flow(
    authenticated_client, monkeypatch
):
    profile_id = str(uuid4())
    fake_sb = _FakeSupabase("test-user-123", profile_id)
    app.dependency_overrides[get_current_user_supabase_client] = lambda: fake_sb

    image_bytes = _make_image_bytes("JPEG")

    monkeypatch.setattr(
        documents_route,
        "extract_text_from_image",
        lambda arr, fname: extract_text_from_image(
            arr, fname, engine=_FakeOcr("Hemoglobin 14.2 g/dL")
        ),
    )
    monkeypatch.setattr(
        documents_route,
        "extract_structured_medical_data",
        lambda pdf_data, doc_type: StructuredExtractionData(
            filename=pdf_data.filename,
            document_type=doc_type,
            extraction_status="needs_review",
            verification_status="pending_user_confirmation",
            total_pages=1,
            ocr_required=True,
            ocr_required_pages=[1],
            ocr_failed_pages=[],
            extracted_fields=ExtractedMedicalFields(
                lab_results=[
                    LabTestResult(
                        test_name="CBC",
                        parameter="Hemoglobin",
                        result_value="14.2",
                        unit="g/dL",
                        reference_range="12-16",
                        report_date="2025-08-20",
                        evidence_text="Hemoglobin 14.2 g/dL",
                        needs_review=False,
                        review_reason=None,
                    )
                ]
            ),
            warnings=["OCR was used for page(s): 1."],
        ),
    )

    upload_res = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": profile_id, "document_type": "lab_report"},
        files={"file": ("august-lab.jpg", image_bytes, "image/jpeg")},
    )
    assert upload_res.status_code == 201
    uploaded = upload_res.json()
    doc_id = uploaded["document_id"]
    assert uploaded["storage_path"].endswith(".jpg")
    assert uploaded["report_date"] == "2025-08-20"
    assert uploaded["extraction_status"] == "pending_confirmation"
    assert uploaded["extraction"]["filename"] == "august-lab.jpg"

    stored_doc = fake_sb.tables["medical_documents"][0]
    assert stored_doc["file_name"] == "august-lab.jpg"
    assert fake_sb.bucket.uploads[uploaded["storage_path"]][1]["content-type"] == "image/jpeg"

    # Confirm extracted results
    confirm_res = authenticated_client.post(
        f"/api/v1/documents/{doc_id}/confirm",
        json={
            "records": [
                {
                    "test_name": "Hemoglobin",
                    "value": 14.2,
                    "unit": "g/dL",
                    "reference_min": None,
                    "reference_max": None,
                    "status": None,
                }
            ]
        },
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "confirmed"
    assert confirm_res.json()["records_inserted"] == 1


def test_retry_extraction_works_for_pending_image_document(
    authenticated_client, monkeypatch
):
    profile_id = str(uuid4())
    doc_id = str(uuid4())
    storage_path = f"test-user-123/{doc_id}.png"
    image_bytes = _make_image_bytes("PNG")

    fake_sb = _FakeSupabase("test-user-123", profile_id)
    fake_sb.bucket.stored[storage_path] = image_bytes
    fake_sb.tables["medical_documents"].append(
        {
            "id": doc_id,
            "profile_id": profile_id,
            "document_type": "lab_report",
            "file_name": "pending-scan.png",
            "storage_path": storage_path,
            "extraction_status": "pending",
        }
    )
    app.dependency_overrides[get_current_user_supabase_client] = lambda: fake_sb

    monkeypatch.setattr(
        documents_route,
        "extract_text_from_image",
        lambda arr, fname: extract_text_from_image(
            arr, fname, engine=_FakeOcr("WBC 6500 /uL")
        ),
    )
    monkeypatch.setattr(
        documents_route,
        "extract_structured_medical_data",
        lambda pdf_data, doc_type: StructuredExtractionData(
            filename=pdf_data.filename,
            document_type=doc_type,
            extraction_status="needs_review",
            verification_status="pending_user_confirmation",
            total_pages=1,
            ocr_required=True,
            ocr_required_pages=[1],
            ocr_failed_pages=[],
            extracted_fields=ExtractedMedicalFields(
                lab_results=[
                    LabTestResult(
                        test_name="WBC",
                        parameter="WBC",
                        result_value="6500",
                        unit="/uL",
                        reference_range="4000-11000",
                        report_date=None,
                        evidence_text="WBC 6500 /uL",
                        needs_review=False,
                        review_reason=None,
                    )
                ]
            ),
            warnings=[],
        ),
    )

    retry_res = authenticated_client.post(f"/api/v1/documents/{doc_id}/retry-extraction")
    assert retry_res.status_code == 200
    body = retry_res.json()
    assert body["extraction_status"] == "pending_confirmation"
    assert body["extraction"]["filename"] == "pending-scan.png"
    assert body["extraction"]["extracted_fields"]["lab_results"][0]["result_value"] == "6500"


def test_pdf_validation_and_extraction_contract_remains_supported():
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Digital blood test report with glucose 90 mg/dL")
    pdf_bytes = document.tobytes()

    assert validate_document(
        pdf_bytes, "application/pdf", "report.pdf"
    ) == ("application/pdf", ".pdf")

    result = extract_text_from_pdf(pdf_bytes)
    assert "glucose 90 mg/dL" in result.pages[0].text
