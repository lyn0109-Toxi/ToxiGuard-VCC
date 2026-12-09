#!/usr/bin/env python3
"""Synthetic local-loader tests; no company documents or product data included."""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_case_data as loader


class ReviewCaseDataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / "sample_case_data.json"
        self.data = {"schema": 1, "case": "Synthetic review", "sources": [{"id": "S1", "title": "Synthetic document", "path": "/private/synthetic/original.pdf", "status": "unconfirmed"}], "issues": [], "methods": [], "observations": [{"value": None, "qualifier": "not_reported", "actual_run_id": None}], "calculations": [], "comparisons": [], "evidence_graph": {"runs": {}}, "analytical_workspace": {"product": {"name": "Synthetic material"}}}
        self.write(self.path, self.data)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def story(self, kind="preparation"):
        return {"id": "synthetic_" + kind, "title": "Compare the supplied preparation", "kind": kind, "facts": [{"label": "Original wording", "value": "Synthetic candidate", "source_id": "S1", "location": "Table 1"}], "evidence_nodes": [{"label": "Original", "detail": "Candidate", "status": "unconfirmed"}], "hypotheses": [{"title": "A possible difference", "mechanism": "Not established", "expected_evidence": "Original worksheet", "status": "candidate"}], "checks": [{"question": "Which preparation was used?", "evidence": "Original worksheet", "discriminates": "Actual execution vs document wording"}], "impact": {"known": ["Different wording"], "unknown": ["Actual batch impact"], "next_action": "Request execution evidence"}, "graphic": {"type": "comparison", "items": [{"label": "Source", "value": "Candidate"}]}}

    def test_unconfigured_returns_none(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(loader.load_configured_case())
        with patch.dict(os.environ, {loader.ENVIRONMENT_KEY: "  "}, clear=True):
            self.assertIsNone(loader.load_configured_case())

    def test_preserves_records_and_hides_paths_by_default(self):
        original = deepcopy(self.data)
        loaded = loader.load_case(self.path)
        self.assertEqual(loaded["name"], "Synthetic review")
        self.assertEqual(loaded["product"]["name"], "Synthetic material")
        self.assertEqual(loaded["observations"], original["observations"])
        self.assertEqual(loaded["evidence_graph"]["runs"], {})
        self.assertFalse(loaded["show_source_paths"])
        self.assertNotIn("path", loaded["public_sources"][0])
        self.assertEqual(loaded["sources"][0]["path"], original["sources"][0]["path"])
        self.assertEqual(json.loads(self.path.read_text()), original)

    def test_environment_load_and_stable_packet_fingerprint(self):
        with patch.dict(os.environ, {loader.ENVIRONMENT_KEY: str(self.path)}, clear=True):
            a = loader.load_configured_case()
            b = loader.load_configured_case()
        self.assertEqual(a["case_fingerprint"], b["case_fingerprint"])
        self.assertEqual(len(a["case_fingerprint"]), 64)
        self.path.write_text(self.path.read_text() + "\n")
        self.assertNotEqual(a["case_fingerprint"], loader.load_case(self.path)["case_fingerprint"])

    def test_local_sidecar_and_optional_causal_companions(self):
        self.write(self.root / "sample_review_stories.json", {"schema": 1, "stories": [self.story()]})
        self.write(self.root / "VCC개선검토" / "VCC_기시법_원인검토.json", {"cases": [{"id": "C1", "cause_status": "not_established"}]})
        self.write(self.root / "VCC개선검토" / "VCC_유연물질_원인검토.json", {"competing_hypotheses": []})
        loaded = loader.load_case(self.path)
        self.assertEqual(len(loaded["stories"]), 1)
        self.assertEqual(loaded["stories"][0]["hypotheses"][0]["status"], "candidate")
        self.assertEqual(loaded["investigations"][0]["cause_status"], "not_established")
        before = loaded["case_fingerprint"]
        self.write(self.root / "VCC개선검토" / "VCC_기시법_원인검토.json", {"cases": []})
        self.assertNotEqual(before, loader.load_case(self.path)["case_fingerprint"])
        self.write(self.root / "sample_review_stories.json", {"schema": 1, "stories": [self.story("formulation")]})
        self.assertNotEqual(before, loader.load_case(self.path)["case_fingerprint"])

    def test_automatic_stories_use_only_supplied_case_facts(self):
        self.data["issues"] = [{"id": "I1", "title": "표준액 조제 농도 차이", "finding": "Synthetic preparation text differs", "impact": "Unknown impact", "request": "Synthetic worksheet", "source": "S1 Table 1"}]
        self.write(self.path, self.data)
        loaded = loader.load_case(self.path)
        self.assertEqual(loaded["stories"][0]["facts"][0]["value"], "Synthetic preparation text differs")
        self.assertEqual(loaded["stories"][0]["kind"], "preparation")
        self.assertFalse(loaded["evidence_graph"]["runs"])

    def test_rejects_urls_nonjson_and_missing_files(self):
        for value in ("https://example.test/case.json", "file:///tmp/case.json", "//server/share/case.json", "\\\\server\\case.json", self.root / "case.py", self.root / "missing.json"):
            with self.subTest(value=str(value)), self.assertRaises(loader.CaseDataError):
                loader.load_case(value)

    def test_rejects_bad_schema_collections_and_nonfinite_values(self):
        for change in ({"schema": 2}, {"schema": True}, {"issues": {}}, {"observations": [1]}, {"analytical_workspace": []}, {"product": []}, {"investigations": {}}):
            bad = {**self.data, **change}
            self.write(self.path, bad)
            with self.assertRaises(loader.CaseDataError):
                loader.load_case(self.path)
        self.path.write_text('{"schema":1,"case":"Synthetic","value":NaN}')
        with self.assertRaises(loader.CaseDataError):
            loader.load_case(self.path)

    def test_rejects_duplicate_json_keys_and_excessive_size(self):
        self.path.write_text('{"schema":1,"schema":1,"case":"Synthetic"}')
        with self.assertRaises(loader.CaseDataError):
            loader.load_case(self.path)
        self.write(self.path, self.data)
        with patch.object(loader, "MAX_CASE_BYTES", 10), self.assertRaises(loader.CaseDataError):
            loader.load_case(self.path)

    def test_rejects_confirmed_hypothesis_and_unknown_fact_source(self):
        story = self.story()
        story["hypotheses"][0]["status"] = "confirmed"
        self.write(self.root / "sample_review_stories.json", {"schema": 1, "stories": [story]})
        with self.assertRaises(loader.CaseDataError):
            loader.load_case(self.path)
        story = self.story()
        story["facts"][0]["source_id"] = "missing"
        self.write(self.root / "sample_review_stories.json", {"schema": 1, "stories": [story]})
        with self.assertRaises(loader.CaseDataError):
            loader.load_case(self.path)

    def test_optional_invalid_review_reports_warning_without_losing_case(self):
        p = self.root / "VCC개선검토" / "VCC_기시법_원인검토.json"
        p.parent.mkdir(parents=True)
        p.write_text("not JSON")
        loaded = loader.load_case(self.path)
        self.assertEqual(loaded["observations"], self.data["observations"])
        self.assertEqual(len(loaded["warnings"]), 1)
        self.assertNotIn(str(self.root), loaded["warnings"][0])

    def test_preview_is_local_bounded_and_source_linked(self):
        p = self.root / "review_previews" / "synthetic.png"
        p.parent.mkdir()
        p.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(16))
        story = self.story()
        story["previews"] = [{"source_id": "S1", "location": "Page 1", "path": "review_previews/synthetic.png", "caption": "Synthetic original"}]
        self.write(self.root / "sample_review_stories.json", {"schema": 1, "stories": [story]})
        loaded = loader.load_case(self.path)
        self.assertEqual(loaded["stories"][0]["previews"][0]["path"], str(p.resolve()))
        for path in ("../outside.png", "https://example.test/image.png", "/tmp/outside.png", "review_previews/missing.png"):
            story["previews"][0]["path"] = path
            self.write(self.root / "sample_review_stories.json", {"schema": 1, "stories": [story]})
            with self.assertRaises(loader.CaseDataError):
                loader.load_case(self.path)

    def test_source_references_are_metadata_never_opened(self):
        self.data["sources"][0]["path"] = "https://example.test/private.pdf"
        self.write(self.path, self.data)
        loaded = loader.load_case(self.path)
        self.assertEqual(loaded["sources"][0]["path"], "https://example.test/private.pdf")
        self.assertFalse(loaded["show_source_paths"])

    def test_preview_symlink_cannot_escape_case_folder(self):
        with tempfile.TemporaryDirectory() as elsewhere:
            outside = Path(elsewhere) / "outside.png"
            outside.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(16))
            (self.root / "linked.png").symlink_to(outside)
            story = self.story()
            story["previews"] = [{"source_id": "S1", "path": "linked.png"}]
            self.write(self.root / "sample_review_stories.json", {"schema": 1, "stories": [story]})
            with self.assertRaises(loader.CaseDataError):
                loader.load_case(self.path)

    def test_source_and_story_ids_are_unique(self):
        self.data["sources"] *= 2
        self.write(self.path, self.data)
        with self.assertRaises(loader.CaseDataError):
            loader.load_case(self.path)
        self.data["sources"] = self.data["sources"][:1]
        self.write(self.path, self.data)
        self.write(self.root / "sample_review_stories.json", {"schema": 1, "stories": [self.story(), self.story()]})
        with self.assertRaises(loader.CaseDataError):
            loader.load_case(self.path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
