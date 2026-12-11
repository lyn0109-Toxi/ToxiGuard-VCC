"""Real local Tesseract smoke test using only a generated synthetic scan.

Ubuntu CI installs Tesseract and its language data through apt before running
this test. Environments without the engine explicitly skip it; a skip does not
claim Linux OCR validation. No customer files or remote OCR services are used.
"""
import io
import math
import os
from pathlib import Path
import re
import shutil
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from document_insights import _row_unit
from pdf_extraction import MAX_RENDER_PIXELS, TesseractOCR, extract_pdf


def synthetic_scan():
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1600, 1200), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=48)
    for y, text in [
        (70, "SYNTHETIC DOCUMENT RECOGNITION CHECK"),
        (155, "Product name: Example Tablets"),
        (240, "Quality report for a generated example only."),
        (325, "Source values require original document review."),
        (410, "This page contains no customer information."),
    ]:
        draw.text((80, y), text, font=font, fill="black")
    # Explicit ruled cells provide a known coordinate target. The reported
    # value occurs only in the right-hand data cell, not in the body prose.
    for y in (565, 765, 965):
        draw.line((80, y, 1520, y), fill="black", width=6)
    for x in (80, 800, 1520):
        draw.line((x, 565, x, 965), fill="black", width=6)
    for position, text in [
        ((125, 625), "Test"), ((845, 625), "Result"),
        ((125, 825), "Assay"), ((845, 825), "99.2%"),
    ]:
        draw.text(position, text, font=font, fill="black")
    output = io.BytesIO()
    # PIL writes an image-only PDF here; there is no selectable text layer.
    image.save(output, format="PDF", resolution=144.0)
    return output.getvalue()


class ActualTesseractPDFSmoke(unittest.TestCase):
    @staticmethod
    def unavailable(reason):
        if os.environ.get('VCC_REQUIRE_TESSERACT') == '1':
            raise AssertionError(reason)
        raise unittest.SkipTest(reason)

    @classmethod
    def setUpClass(cls):
        if not shutil.which("tesseract"):
            cls.unavailable("Tesseract is not installed; real Linux OCR smoke was not executed.")
        engine = TesseractOCR()
        try:
            if not engine.available:
                cls.unavailable("Tesseract language data is unavailable; real OCR smoke was not executed.")
            if "eng" not in engine.languages.split("+"):
                cls.unavailable("English Tesseract language data is unavailable; synthetic OCR smoke was not executed.")
        finally:
            engine.close()

    def test_image_pdf_reaches_real_tesseract_with_literal_value_and_cell_coordinates(self):
        from pypdf import PdfReader

        content = synthetic_scan()
        reader = PdfReader(io.BytesIO(content))
        self.assertEqual((reader.pages[0].extract_text() or "").strip(), "")
        units, metadata, truncated = extract_pdf(
            content, max_pages=2, max_chars=20000, max_units=100,
            row_unit=_row_unit, pdf_layout=True, time_budget=60,
            engine_factory=lambda: (TesseractOCR(), "tesseract"),
        )
        self.assertFalse(truncated)
        self.assertEqual(metadata["pdf_pages"], 1)
        self.assertEqual(metadata["processed_pages"], [1])
        self.assertEqual(metadata["ocr_pages"], [1])
        self.assertEqual(metadata["ocr_engine"], "tesseract")
        for key in ("unreadable_pages", "ocr_unavailable_pages", "ocr_failed_pages", "pending_pages"):
            self.assertEqual(metadata[key], [], key)
        self.assertTrue(units)
        for unit in units:
            self.assertEqual(unit["source_ref"]["page"], 1)
            self.assertTrue(unit["source_ref"]["ocr"])
            self.assertEqual(unit["source_ref"]["verification"], "ocr_unverified")
            self.assertEqual(unit["source_ref"]["extraction_method"], "tesseract")
        self.assertRegex("\n".join(unit["text"] for unit in units), r"99\.2\s*%")

        # Checking the known value's own cell catches orientation/coordinate
        # mismatches that a text-only OCR assertion would miss.
        rows = [unit for unit in units if unit["source_ref"].get("table")
                and re.search(r"99\.2\s*%", unit["text"])]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        reference = row["source_ref"]
        self.assertEqual(reference["bbox_units"], "upright_image_pixels")
        cells = row["text"].split("\t")
        index = next(index for index, cell in enumerate(cells) if re.search(r"99\.2\s*%", cell))
        box = reference["cell_bboxes"][index]
        self.assertEqual(len(box), 4)
        self.assertTrue(all(isinstance(value, (int, float)) and math.isfinite(value) for value in box))
        self.assertLess(box[0], box[2])
        self.assertLess(box[1], box[3])
        table_box = reference["bbox"]
        self.assertGreater((box[0] + box[2]) / 2, (table_box[0] + table_box[2]) / 2)

        page = reader.pages[0]
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        scale = min(200 / 72, math.sqrt(MAX_RENDER_PIXELS / (width * height)))
        rendered_width, rendered_height = math.ceil(width * scale), math.ceil(height * scale)
        rotation = reference.get("page_rotation_clockwise", 0)
        self.assertIn(rotation, (0, 90, 180, 270))
        if rotation in (90, 270):
            rendered_width, rendered_height = rendered_height, rendered_width
        self.assertGreaterEqual(box[0], 0)
        self.assertGreaterEqual(box[1], 0)
        self.assertLessEqual(box[2], rendered_width + 1)
        self.assertLessEqual(box[3], rendered_height + 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
