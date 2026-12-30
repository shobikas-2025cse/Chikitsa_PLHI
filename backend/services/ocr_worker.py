"""Isolated subprocess worker for PaddleOCR execution.

Running PaddleOCR in a dedicated single-thread subprocess prevents PaddlePaddle /
OpenBLAS C++ threads from deadlocking or starving the FastAPI uvicorn server.
"""

from __future__ import annotations

import atexit
import base64
from io import BytesIO
import json
import logging
import os
from queue import Empty, Queue
import subprocess
import sys
from threading import Lock, Thread
from typing import Any

import numpy as np
from PIL import Image, ImageOps

logger = logging.getLogger("uvicorn.error")

MAX_OCR_IMAGE_DIMENSION = 1600
HIGH_DETAIL_OCR_DIMENSION = 2000
DEFAULT_OCR_TIMEOUT_SECONDS = 90.0
OCR_DETECTION_MODEL = "PP-OCRv6_small_det"
OCR_RECOGNITION_MODEL = "PP-OCRv6_tiny_rec"
OCR_CPU_THREADS = 4
OCR_REC_BATCH_SIZE = 16
_STARTUP_ENV_DEFAULTS = {
    "FLAGS_use_mkldnn": "0",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True",
}


def resize_for_ocr(
    image: np.ndarray,
    *,
    max_dimension: int = MAX_OCR_IMAGE_DIMENSION,
    enhance_contrast: bool = False,
) -> np.ndarray:
    """Downscale oversized RGB images while preserving aspect ratio and optionally boost faint contrast."""
    if image.ndim != 3 or max_dimension <= 0:
        return image
    height, width = image.shape[:2]
    longest = max(height, width)
    pil_image = Image.fromarray(np.ascontiguousarray(image))
    if longest > max_dimension:
        scale = max_dimension / float(longest)
        new_width = max(1, int(round(width * scale)))
        new_height = max(1, int(round(height * scale)))
        resampling = getattr(Image, "Resampling", Image).LANCZOS
        pil_image = pil_image.resize((new_width, new_height), resampling)
    if enhance_contrast:
        pil_image = ImageOps.autocontrast(pil_image, cutoff=1)
    return np.ascontiguousarray(np.asarray(pil_image, dtype=np.uint8))


def _box_bounds(box: Any) -> tuple[float, float, float, float] | None:
    """Return (x_min, y_min, x_max, y_max) from a PaddleOCR box or polygon."""
    try:
        arr = np.asarray(box, dtype=float)
    except Exception:
        return None
    if arr.ndim == 1 and arr.size == 4:
        x1, y1, x2, y2 = (float(arr[0]), float(arr[1]), float(arr[2]), float(arr[3]))
        return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
    if arr.ndim == 2 and arr.shape[0] >= 2 and arr.shape[1] >= 2:
        xs = arr[:, 0]
        ys = arr[:, 1]
        return float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())
    return None


def _group_boxes_into_lines(
    texts: list[str],
    boxes: list[Any],
) -> list[str]:
    """Order detected OCR segments top-to-bottom and left-to-right by visual row."""
    entries: list[tuple[float, float, float, str]] = []
    heights: list[float] = []
    for raw_text, raw_box in zip(texts, boxes):
        cleaned = str(raw_text).strip()
        if not cleaned:
            continue
        bounds = _box_bounds(raw_box)
        if bounds is None:
            return []
        x_min, y_min, _x_max, y_max = bounds
        height = max(1.0, y_max - y_min)
        y_center = (y_min + y_max) / 2.0
        entries.append((y_center, x_min, height, cleaned))
        heights.append(height)

    if not entries:
        return []

    median_height = float(np.median(heights)) if heights else 14.0
    row_tolerance = max(8.0, median_height * 0.55)
    entries.sort(key=lambda item: (item[0], item[1]))

    rows: list[list[tuple[float, float, float, str]]] = []
    row_centers: list[float] = []
    for entry in entries:
        y_center = entry[0]
        if rows and abs(y_center - row_centers[-1]) <= row_tolerance:
            rows[-1].append(entry)
            row_centers[-1] = sum(item[0] for item in rows[-1]) / len(rows[-1])
        else:
            rows.append([entry])
            row_centers.append(y_center)

    lines: list[str] = []
    for row in rows:
        row.sort(key=lambda item: item[1])
        lines.append("  ".join(item[3] for item in row))
    return lines


def extract_recognized_text(results: Any) -> str:
    """Extract spatially ordered text lines from PaddleOCR predict() output."""
    if results is None:
        return ""
    if not isinstance(results, (list, tuple)):
        results = [results]

    lines: list[str] = []
    for result in results:
        value = getattr(result, "json", None)
        if callable(value):
            value = value()
        if isinstance(value, dict):
            nested = value.get("res")
            data = nested if isinstance(nested, dict) else value
        elif isinstance(result, dict):
            nested = result.get("res")
            data = nested if isinstance(nested, dict) else result
        else:
            data = {}

        texts = data.get("rec_texts", [])
        boxes = data.get("rec_boxes")
        if boxes is None:
            boxes = data.get("rec_polys")
        if boxes is None:
            boxes = data.get("dt_polys")

        if (
            isinstance(texts, (list, tuple))
            and boxes is not None
            and len(texts) == len(boxes)
            and len(texts) > 0
        ):
            grouped = _group_boxes_into_lines(list(texts), list(boxes))
            if grouped:
                lines.extend(grouped)
                continue

        if isinstance(texts, (list, tuple)):
            lines.extend(str(text).strip() for text in texts if str(text).strip())
        elif isinstance(texts, str) and texts.strip():
            lines.append(texts.strip())
        elif isinstance(data.get("rec_text"), str) and data["rec_text"].strip():
            lines.append(data["rec_text"].strip())
    return "\n".join(lines)


class _OcrWorkerClient:
    """Thread-safe persistent subprocess client with hard per-request timeout."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._line_queue: Queue[str | None] | None = None

    def _spawn(self) -> None:
        env = os.environ.copy()
        for key, value in _STARTUP_ENV_DEFAULTS.items():
            env.setdefault(key, value)
        env["PYTHONUNBUFFERED"] = "1"

        proc = subprocess.Popen(
            [sys.executable, "-u", "-m", "backend.services.ocr_worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=env,
        )
        queue: Queue[str | None] = Queue()

        def _pump_stdout() -> None:
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    queue.put(line)
            finally:
                queue.put(None)

        Thread(target=_pump_stdout, daemon=True).start()
        self._proc = proc
        self._line_queue = queue

    def shutdown(self) -> None:
        proc = self._proc
        self._proc = None
        self._line_queue = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=2)
        except Exception:
            pass
        for stream in (proc.stdin, proc.stdout):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

    def predict_text(
        self,
        image: np.ndarray,
        *,
        timeout_seconds: float = DEFAULT_OCR_TIMEOUT_SECONDS,
        high_detail: bool = False,
    ) -> str:
        prepared = resize_for_ocr(
            image,
            max_dimension=(
                HIGH_DETAIL_OCR_DIMENSION if high_detail else MAX_OCR_IMAGE_DIMENSION
            ),
            enhance_contrast=high_detail,
        )
        buffer = BytesIO()
        Image.fromarray(prepared).save(buffer, format="PNG", compress_level=1)
        payload = json.dumps({"image_b64": base64.b64encode(buffer.getvalue()).decode("ascii")})

        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                self.shutdown()
                self._spawn()

            assert self._proc is not None
            assert self._proc.stdin is not None
            assert self._line_queue is not None

            try:
                self._proc.stdin.write(payload + "\n")
                self._proc.stdin.flush()
            except Exception as exc:
                self.shutdown()
                raise RuntimeError("OCR worker failed to accept image") from exc

            try:
                raw_line = self._line_queue.get(timeout=timeout_seconds)
            except Empty as exc:
                self.shutdown()
                raise TimeoutError("OCR worker timed out") from exc

            if raw_line is None:
                self.shutdown()
                raise RuntimeError("OCR worker exited unexpectedly")

            try:
                response = json.loads(raw_line)
            except ValueError as exc:
                self.shutdown()
                raise RuntimeError("OCR worker returned invalid response") from exc

            if not isinstance(response, dict) or not response.get("ok"):
                raise RuntimeError("OCR worker prediction failed")
            text = response.get("text", "")
            return text if isinstance(text, str) else ""

    def warmup(self, *, timeout_seconds: float = 45.0) -> bool:
        """Spawn the worker subprocess early and preload OCR models into RAM."""
        payload = json.dumps({"ping": True, "warmup": True})
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                self.shutdown()
                self._spawn()

            assert self._proc is not None
            assert self._proc.stdin is not None
            assert self._line_queue is not None
            try:
                self._proc.stdin.write(payload + "\n")
                self._proc.stdin.flush()
                raw_line = self._line_queue.get(timeout=timeout_seconds)
            except Exception:
                self.shutdown()
                return False

            if raw_line is None:
                self.shutdown()
                return False
            try:
                response = json.loads(raw_line)
            except ValueError:
                self.shutdown()
                return False
            return bool(isinstance(response, dict) and response.get("ok"))


_worker_client = _OcrWorkerClient()
atexit.register(_worker_client.shutdown)


def run_isolated_ocr(
    image: np.ndarray,
    *,
    timeout_seconds: float = DEFAULT_OCR_TIMEOUT_SECONDS,
    high_detail: bool = False,
) -> str:
    """Run PaddleOCR in the isolated worker process with a hard timeout."""
    return _worker_client.predict_text(
        image,
        timeout_seconds=timeout_seconds,
        high_detail=high_detail,
    )


def warmup_ocr_worker(*, timeout_seconds: float = 240.0) -> bool:
    """Preload the isolated PaddleOCR worker so uploads skip cold-start latency."""
    logger.info("Starting CPU OCR worker. First use may download PaddleX models.")
    try:
        ready = _worker_client.warmup(timeout_seconds=timeout_seconds)
    except OSError as exc:
        logger.error("Cannot start OCR subprocess (%s)", type(exc).__name__)
        return False
    if ready:
        logger.info("CPU OCR worker ready")
    else:
        logger.error("OCR warmup failed. Check model connectivity, cache permissions and memory. OCR will retry on demand.")
    return ready


def shutdown_ocr_worker() -> None:
    """Terminate the persistent OCR worker subprocess if running."""
    _worker_client.shutdown()


def _worker_main() -> None:
    """Subprocess entrypoint reading JSON image requests from stdin."""
    for key, value in _STARTUP_ENV_DEFAULTS.items():
        os.environ.setdefault(key, value)

    protocol_out = sys.stdout
    # PaddleOCR/PaddleX emit status lines to stdout; redirect them away from the JSON pipe.
    sys.stdout = sys.stderr

    from paddleocr import PaddleOCR

    engine: Any | None = None

    def _ensure_engine() -> Any:
        nonlocal engine
        if engine is None:
            engine = PaddleOCR(
                device="cpu",
                text_detection_model_name=OCR_DETECTION_MODEL,
                text_recognition_model_name=OCR_RECOGNITION_MODEL,
                text_recognition_batch_size=OCR_REC_BATCH_SIZE,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                engine="paddle",
                enable_mkldnn=False,
                cpu_threads=OCR_CPU_THREADS,
            )
        return engine

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            request = json.loads(raw)
            if request.get("ping"):
                if request.get("warmup"):
                    _ensure_engine()
                response = {"ok": True, "text": ""}
            else:
                image_bytes = base64.b64decode(request["image_b64"])
                with Image.open(BytesIO(image_bytes)) as img:
                    rgb = img.convert("RGB")
                    array = np.ascontiguousarray(np.asarray(rgb, dtype=np.uint8))
                active = _ensure_engine()
                text = extract_recognized_text(active.predict(array))
                response = {"ok": True, "text": text}
        except Exception:
            response = {"ok": False}

        protocol_out.write(json.dumps(response) + "\n")
        protocol_out.flush()


if __name__ == "__main__":
    _worker_main()
