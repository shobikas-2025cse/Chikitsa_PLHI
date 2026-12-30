"""Manual real-engine check using only generated pixels. Run from repository root."""

import numpy as np
import pymupdf
from PIL import Image

from backend.services.ocr_worker import run_isolated_ocr, shutdown_ocr_worker


def main() -> None:
    with pymupdf.open() as document:
        page = document.new_page(width=400, height=140)
        page.insert_text((25, 45), "Synthetic Lab Report", fontsize=24)
        page.insert_text((25, 95), "Glucose 105 mg/dL", fontsize=24)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
        rgb = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        try:
            text = run_isolated_ocr(np.asarray(rgb), timeout_seconds=240)
            if "glucose" not in text.lower() or "105" not in text:
                raise RuntimeError("Synthetic glucose result was not recognized")
            print("Synthetic OCR passed")
        finally:
            shutdown_ocr_worker()


if __name__ == "__main__":
    main()
