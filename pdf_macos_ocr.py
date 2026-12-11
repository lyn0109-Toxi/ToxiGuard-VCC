"""Bounded, offline Apple Vision OCR for the macOS development environment.

Linux deployment uses the Tesseract path in the PDF extractor. This fallback
keeps macOS scans usable without requiring an external OCR service. Compilation
and page images live in an instance-private temporary directory, deleted by
``close``. Recognition confidence is not factual or regulatory verification.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time


class MacVisionOCR:
    """Recognize words in the returned clockwise-corrected image coordinates."""

    def __init__(self, *, compile_timeout: float = 90.0):
        self.available = False
        self.error = ""
        self.languages: list[str] = []
        self._temporary = None
        self._binary = None
        self._counter = 0
        self.initialization_seconds = 0.0
        compiler = Path("/usr/bin/swiftc")
        source = Path(__file__).with_name("pdf_ocr_macos.swift")
        if sys.platform != "darwin" or not compiler.is_file() or not source.is_file():
            self.error = "Apple Vision OCR is unavailable on this platform."
            return
        started = time.monotonic()
        try:
            self._temporary = tempfile.TemporaryDirectory(prefix="vcc-vision-")
            directory = Path(self._temporary.name)
            self._binary = directory / "vision-ocr"
            process = subprocess.run(
                [str(compiler), str(source), "-o", str(self._binary),
                 "-module-cache-path", str(directory / "module-cache")],
                capture_output=True, timeout=max(0.1, min(120.0, float(compile_timeout))),
            )
            if process.returncode != 0 or not self._binary.is_file():
                self.error = "Apple Vision OCR could not be initialized."
                self.close()
                return
            self.available = True
        except subprocess.TimeoutExpired:
            self.error = "Apple Vision OCR initialization timed out."
            self.close()
        except (OSError, ValueError):
            self.error = "Apple Vision OCR could not be initialized."
            self.close()
        finally:
            self.initialization_seconds = round(time.monotonic() - started, 3)

    def _request(self, request: dict, deadline: float) -> dict:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Apple Vision OCR timed out.")
        try:
            process = subprocess.run(
                [str(self._binary)], input=json.dumps(request).encode("utf-8"),
                capture_output=True, timeout=remaining,
            )
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError("Apple Vision OCR timed out.") from exc
        if len(process.stdout) > 32 * 1024 * 1024:
            raise RuntimeError("Apple Vision recognition failed.")
        response = json.loads(process.stdout)
        if not isinstance(response, dict) or response.get("error"):
            detail = response.get("error", "") if isinstance(response, dict) else ""
            raise RuntimeError(detail or "Apple Vision recognition failed.")
        if process.returncode != 0:
            raise RuntimeError("Apple Vision recognition failed.")
        return response

    def recognize(self, image, timeout: float) -> tuple[list[dict], int]:
        """Return OCR words and clockwise rotation (0, 90, 180, or 270).

        Bounding boxes use top-left pixel coordinates in the image produced by
        ``image.rotate(-rotation, expand=True)``. No inferred values, layout
        cells, or compliance judgments are created here.
        """
        if not self.available:
            raise RuntimeError(self.error or "Apple Vision OCR is unavailable.")
        if not math.isfinite(timeout) or timeout <= 0:
            raise TimeoutError("Apple Vision OCR timed out.")
        deadline = time.monotonic() + timeout
        self._counter += 1
        directory = Path(self._temporary.name)
        stem = f"page-{self._counter}"
        paths = []
        try:
            # Probe the physically rotated image, avoiding assumptions about
            # the coordinate convention used by an orientation hint.
            probe = image.convert("RGB")
            probe.thumbnail((1200, 1200))
            probes = []
            for rotation in (0, 90, 180, 270):
                path = directory / f"{stem}-probe-{rotation}.png"
                probe.rotate(-rotation, expand=True).save(path, format="PNG")
                paths.append(path)
                probes.append({"path": str(path), "rotation": rotation})
            orientation = self._request({"mode": "orientation", "probes": probes}, deadline)
            rotation = orientation.get("rotation", 0)
            if type(rotation) is not int or rotation not in (0, 90, 180, 270):
                raise ValueError("Invalid OCR image orientation.")
            upright = image.convert("RGB").rotate(-rotation, expand=True)
            page_path = directory / f"{stem}-upright.png"
            paths.append(page_path)
            upright.save(page_path, format="PNG")
            response = self._request({"mode": "text", "image": str(page_path)}, deadline)
            words = response.get("words", [])
            if not isinstance(words, list) or len(words) > 30000:
                raise ValueError("Invalid OCR word collection.")
            clean = []
            for word in words:
                if not isinstance(word, dict) or not isinstance(word.get("text"), str):
                    raise ValueError("Invalid OCR word.")
                values = [word.get(key) for key in ("left", "top", "width", "height", "confidence")]
                if any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in values):
                    raise ValueError("Invalid OCR geometry.")
                left, top, width, height, confidence = values
                if not (0 <= left <= upright.width and 0 <= top <= upright.height
                        and 0 < width <= upright.width - left + 0.01
                        and 0 < height <= upright.height - top + 0.01
                        and 0 <= confidence <= 1):
                    raise ValueError("OCR geometry lies outside the corrected image.")
                if word["text"].strip():
                    clean.append({"text": word["text"][:4096], "left": float(left),
                                  "top": float(top), "width": float(width),
                                  "height": float(height), "confidence": float(confidence)})
            self.languages = [str(language) for language in response.get("languages", [])]
            return clean, rotation
        finally:
            for path in paths:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

    def close(self):
        self.available = False
        if self._temporary is not None:
            self._temporary.cleanup()
            self._temporary = None
        self._binary = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
