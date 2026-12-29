from types import SimpleNamespace
from typing import Any

import pymupdf

from backend.services.ocr_service import extract_ocr_text
from backend.services.pdf_extractor import extract_text_from_pdf


def _build_pdf(page_texts: list[str]) -> bytes:
    document = pymupdf.open()
    for text in page_texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    return document.tobytes()


class _FakeOcr:
    def __init__(self, outputs: list[str | Exception]) -> None:
        self.outputs = outputs
        self.inputs: list[Any] = []

    def predict(self, image: Any) -> list[SimpleNamespace]:
        self.inputs.append(image)
        output = self.outputs[len(self.inputs) - 1]
        if isinstance(output, Exception):
            raise output
        return [SimpleNamespace(json={"res": {"rec_texts": output.splitlines()}})]


def test_digital_pdf_does_not_initialize_or_call_ocr() -> None:
    pdf_bytes = _build_pdf(["A sufficiently long digital medical report text."])
    extraction = extract_text_from_pdf(pdf_bytes)
    engine = _FakeOcr([])

    result = extract_ocr_text(pdf_bytes, extraction, engine=engine)

    assert result.pages[0].text == extraction.pages[0].text
    assert result.pages[0].ocr_status == "not_required"
    assert engine.inputs == []


def test_scanned_pdf_is_rendered_and_ocr_text_is_returned_with_page_number() -> None:
    pdf_bytes = _build_pdf([""])
    extraction = extract_text_from_pdf(pdf_bytes)
    engine = _FakeOcr(["Prescription\nMetformin 500 mg"])

    result = extract_ocr_text(pdf_bytes, extraction, engine=engine)

    assert result.pages[0].page_number == 1
    assert result.pages[0].text == "Prescription\nMetformin 500 mg"
    assert result.pages[0].ocr_required is True
    assert result.pages[0].ocr_status == "completed"
    assert result.extraction_status == "completed"
    assert len(engine.inputs) == 1


def test_mixed_pdf_ocr_runs_only_for_flagged_page_and_preserves_digital_text() -> None:
    digital_text = "Digital report text with sufficient characters to pass detection."
    pdf_bytes = _build_pdf([digital_text, ""])
    extraction = extract_text_from_pdf(pdf_bytes)
    engine = _FakeOcr(["Scanned page lab result: glucose 95 mg/dL"])

    result = extract_ocr_text(pdf_bytes, extraction, engine=engine)

    assert result.pages[0].text == digital_text
    assert result.pages[0].ocr_status == "not_required"
    assert "glucose 95 mg/dL" in result.pages[1].text
    assert result.pages[1].page_number == 2
    assert result.pages[1].ocr_status == "completed"
    assert len(engine.inputs) == 1


def test_ocr_failure_isolated_to_page_and_retains_existing_text() -> None:
    pdf_bytes = _build_pdf(["", ""])
    extraction = extract_text_from_pdf(pdf_bytes)
    engine = _FakeOcr([RuntimeError("private runtime detail"), "Readable second page"])

    result = extract_ocr_text(pdf_bytes, extraction, engine=engine)

    assert result.pages[0].ocr_status == "failed"
    assert result.pages[0].text == ""
    assert result.pages[1].ocr_status == "completed"
    assert result.pages[1].text == "Readable second page"
    assert result.extraction_status == "ocr_required"
    assert "private runtime detail" not in str(result.model_dump())


def test_paddle_engine_initialization_failure_marks_only_required_pages_failed(monkeypatch) -> None:
    from backend.services import ocr_service

    pdf_bytes = _build_pdf(["", "Digital report has enough characters for extraction."])
    extraction = extract_text_from_pdf(pdf_bytes)
    monkeypatch.setattr(ocr_service, "_get_ocr_engine", lambda: (_ for _ in ()).throw(ImportError()))

    result = extract_ocr_text(pdf_bytes, extraction)

    assert result.pages[0].ocr_status == "failed"
    assert result.pages[1].ocr_status == "not_required"


def test_resize_for_ocr_bounds_oversized_images_without_touching_normal_images() -> None:
    import numpy as np
    from backend.services.ocr_worker import MAX_OCR_IMAGE_DIMENSION, resize_for_ocr

    small = np.zeros((400, 600, 3), dtype=np.uint8)
    assert resize_for_ocr(small).shape == (400, 600, 3)

    oversized = np.zeros((3200, 2400, 3), dtype=np.uint8)
    resized = resize_for_ocr(oversized)
    assert resized.shape == (MAX_OCR_IMAGE_DIMENSION, 1200, 3)
    assert resized.flags["C_CONTIGUOUS"]


def test_isolated_ocr_worker_timeout_kills_hung_process_and_fails_page_safely(monkeypatch) -> None:
    import subprocess
    import sys
    from queue import Queue
    from threading import Thread
    import numpy as np

    from backend.services import ocr_service
    from backend.services.image_extractor import extract_text_from_image
    from backend.services.ocr_worker import _OcrWorkerClient

    client = _OcrWorkerClient()
    spawned_pids: list[int] = []

    def fake_spawn() -> None:
        proc = subprocess.Popen(
            [sys.executable, "-c", "import sys, time; sys.stdin.readline(); time.sleep(10)"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        spawned_pids.append(proc.pid)
        queue: Queue[str | None] = Queue()

        def pump() -> None:
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    queue.put(line)
            finally:
                queue.put(None)

        Thread(target=pump, daemon=True).start()
        client._proc = proc
        client._line_queue = queue

    monkeypatch.setattr(client, "_spawn", fake_spawn)
    monkeypatch.setattr(
        ocr_service,
        "run_isolated_ocr",
        lambda image: client.predict_text(image, timeout_seconds=0.15),
    )

    from backend.services import image_extractor

    monkeypatch.setattr(
        image_extractor,
        "run_isolated_ocr",
        lambda image: client.predict_text(image, timeout_seconds=0.15),
    )

    pdf_bytes = _build_pdf([""])
    extraction = extract_text_from_pdf(pdf_bytes)
    pdf_result = extract_ocr_text(pdf_bytes, extraction)
    assert pdf_result.pages[0].ocr_status == "failed"
    assert pdf_result.extraction_status == "ocr_required"

    image_result = extract_text_from_image(np.zeros((80, 40, 3), dtype=np.uint8), "report.jpg")
    assert image_result.pages[0].ocr_status == "failed"
    assert image_result.extraction_status == "ocr_required"
    assert len(spawned_pids) == 2
    assert client._proc is None


def test_ocr_worker_warmup_and_fast_model_defaults(monkeypatch) -> None:
    import json
    from queue import Queue
    from backend.services.ocr_worker import (
        OCR_CPU_THREADS,
        OCR_DETECTION_MODEL,
        OCR_RECOGNITION_MODEL,
        _OcrWorkerClient,
    )

    assert OCR_DETECTION_MODEL == "PP-OCRv6_small_det"
    assert OCR_RECOGNITION_MODEL == "PP-OCRv6_tiny_rec"
    assert OCR_CPU_THREADS == 4

    client = _OcrWorkerClient()
    sent_payloads: list[dict] = []

    class _Stdin:
        def write(self, data: str) -> None:
            sent_payloads.append(json.loads(data))

        def flush(self) -> None:
            pass

        def close(self) -> None:
            pass

    class _Proc:
        stdin = _Stdin()
        stdout = None

        def poll(self):
            return None

        def kill(self) -> None:
            pass

        def wait(self, timeout=None) -> None:
            pass

    def fake_spawn() -> None:
        q: Queue[str | None] = Queue()
        q.put(json.dumps({"ok": True, "text": ""}))
        client._proc = _Proc()  # type: ignore[assignment]
        client._line_queue = q

    monkeypatch.setattr(client, "_spawn", fake_spawn)
    assert client.warmup(timeout_seconds=1.0) is True
    assert sent_payloads == [{"ping": True, "warmup": True}]
    client.shutdown()

