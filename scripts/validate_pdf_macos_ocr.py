"""Mocked macOS OCR compilation bounds; does not invoke Swift or Vision."""
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pdf_macos_ocr import MacVisionOCR


class CompilationBounds(unittest.TestCase):
    def initialize(self,**kwargs):
        with patch('pdf_macos_ocr.sys.platform','darwin'),\
             patch('pdf_macos_ocr.Path.is_file',return_value=True),\
             patch('pdf_macos_ocr.subprocess.run',return_value=SimpleNamespace(returncode=0)) as run:
            with MacVisionOCR(**kwargs) as engine:
                available=engine.available
                duration=engine.initialization_seconds
            return available,duration,run.call_args.kwargs['timeout']

    def test_cold_compilation_default_is_ninety_seconds(self):
        available,duration,timeout=self.initialize()
        self.assertTrue(available);self.assertEqual(timeout,90.)
        self.assertGreaterEqual(duration,0)

    def test_requested_time_over_old_fortyfive_second_cap_is_retained(self):
        self.assertEqual(self.initialize(compile_timeout=100)[2],100.)
        self.assertEqual(self.initialize(compile_timeout=5)[2],5.)

    def test_hard_compilation_cap_and_positive_floor_remain_bounded(self):
        self.assertEqual(self.initialize(compile_timeout=500)[2],120.)
        self.assertEqual(self.initialize(compile_timeout=-10)[2],.1)

    def test_timeout_is_explicit_unavailable_and_records_elapsed_time(self):
        with patch('pdf_macos_ocr.sys.platform','darwin'),\
             patch('pdf_macos_ocr.Path.is_file',return_value=True),\
             patch('pdf_macos_ocr.subprocess.run',side_effect=subprocess.TimeoutExpired(['swiftc'],90)):
            with MacVisionOCR() as engine:
                self.assertFalse(engine.available)
                self.assertEqual(engine.error,'Apple Vision OCR initialization timed out.')
                self.assertGreaterEqual(engine.initialization_seconds,0)


if __name__=='__main__':unittest.main(verbosity=2)
