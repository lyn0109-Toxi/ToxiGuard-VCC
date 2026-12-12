"""Synthetic-only checks; no original business documents or live services are read."""
from __future__ import annotations
import ast
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sokcheong_dossier import (API_PATH, DossierError, MAX_BYTES, _NoRedirect,
    compare_validation, label, load_live, load_private_path, load_snapshot_bytes,
    validate_dossier, validate_local_url)

URL = "http://127.0.0.1:4173" + API_PATH
ROOT = Path(__file__).resolve().parents[1]


def bi(text):
    return {"ko": "가상 " + text, "en": "Fictional " + text}


def fixture():
    sources = [{"id": "fictional-care", "label": "Fictional care report", "sha256": "a" * 64,
                "role": "validation", "variant": "care"},
               {"id": "fictional-cue", "label": "Fictional cue report", "sha256": "b" * 64,
                "role": "validation", "variant": "cue"}]
    variants = []
    for variant_id, r_limit, accuracy, precision in [("care", .999, (98, 102), 2), ("cue", .99, (90, 110), 5)]:
        source = next(source for source in sources if source["variant"] == variant_id)
        evidence = [{"documentId": source["id"], "sha256": source["sha256"], "page": 2}]
        def row(id, characteristic, metric, criterion, result, scope="summary"):
            return {"id": id, "analyte": "Fictional analyte", "group": "GC", "characteristic": characteristic,
                    "metric": metric, "criterion": criterion, "result": result, "resultScope": scope,
                    "note": bi("review note"), "evidence": copy.deepcopy(evidence)}
        variants.append({"id": variant_id, "title": bi(variant_id),
            "identity": {"specificationProductLabel": "Fictional specification " + variant_id,
                         "validationProductLabel": "Fictional validation " + variant_id,
                         "mappingStatus": "unconfirmed", "note": bi("identity needs review")},
            "specificationItems": [{"id": "fictional-assay", "name": bi("assay"), "method": bi("GC method"),
                "criterion": bi("product criterion"), "purpose": bi("review purpose"),
                "rationale": {"status": "partial", "documented": bi("source-stated rationale"),
                              "interpretation": bi("reviewer interpretation"), "missing": bi("evidence needed")},
                "evidence": copy.deepcopy(evidence)}],
            "validationRows": [row("linearity", "Linearity", "R", {"rule": "gte", "min": r_limit}, {"value": .9984}),
                row("accuracy", "Accuracy", "%", {"rule": "between", "min": accuracy[0], "max": accuracy[1]}, {"min": 97.5, "max": 100.4}),
                row("precision", "Precision", "RSD %", {"rule": "lte", "max": precision}, {"value": 3.0}),
                row("detail", "Linearity", "R", None, {"value": .9984}, "detail-mean")],
            "interpretation": [{"id": "fact", "title": bi("fact"), "kind": "document-fact", "priority": "info", "text": bi("source observation"), "evidence": copy.deepcopy(evidence)},
                {"id": "interpretation", "title": bi("interpretation"), "kind": "reviewer-interpretation", "priority": "attention", "text": bi("human interpretation"), "evidence": []},
                {"id": "open", "title": bi("open point"), "kind": "unresolved", "priority": "attention", "text": bi("unresolved issue"), "evidence": []}],
            "questions": [{"id": "q1", "text": bi("clarification request"), "evidence": copy.deepcopy(evidence)}]})
    # Only this specifically curated fictional row establishes the aggregation.
    for variant in variants:
        accuracy = variant["validationRows"][1]
        accuracy["analyte"] = "Fictional L-menthol"
        accuracy["note"] = {"ko": "가상 L-멘톨 정확도: 농도별 평균의 범위이며 개별 9회 측정값 전체 범위가 아닙니다.",
                            "en": "Fictional L-menthol accuracy: the range covers concentration-level means, not all nine individual measurements."}
    return {"version": 1, "kind": "sokcheong-method-review", "id": "fictional-sokcheong", "title": bi("review dossier"),
            "revision": "fictional-1", "approval": False, "audience": "external-review-draft", "summary": bi("source review"),
            "sources": sources, "guidance": [{"id": "fictional-guidance", "title": bi("guidance"),
                "url": "https://example.org/fictional-guidance", "scopeNote": bi("guidance scope")}], "variants": variants}


def proof(dossier):
    return {"mode": "live-api", "status": "current", "sources": [{"documentId": source["id"], "status": "current",
            "expectedHash": source["sha256"], "actualHash": source["sha256"], "verifiedAt": "2026-12-09T10:00:00Z"}
            for source in dossier["sources"]]}


def blob(value):
    return json.dumps(value).encode()


class DossierReaderTests(unittest.TestCase):
    def test_schema_preserves_original_fields_and_does_not_mutate_input(self):
        data = fixture(); before = copy.deepcopy(data)
        self.assertEqual(validate_dossier(data), before)
        self.assertEqual(data, before)
        self.assertEqual(label(bi("note"), "ko"), "가상 note")
        self.assertEqual(label(bi("note"), "en"), "Fictional note")

    def test_snapshot_discards_forged_live_verification(self):
        data = fixture(); data["verification"] = proof(data)
        package = load_snapshot_bytes(blob(data))
        self.assertEqual(package["verification"]["mode"], "snapshot")
        self.assertEqual(package["verification"]["status"], "unverified")
        self.assertTrue(all(row["status"] == "unverified" and "actualHash" not in row for row in package["verification"]["sources"]))
        self.assertNotIn("verification", package["dossier"])
        self.assertFalse(package["dossier"]["approval"])

    def test_private_file_stays_a_snapshot_even_when_it_contains_live_claims(self):
        data = fixture(); data["verification"] = proof(data)
        with tempfile.TemporaryDirectory(prefix="fictional-vcc-private-") as folder:
            path = Path(folder) / "review.json"; path.write_bytes(blob(data))
            self.assertEqual(load_private_path(path)["verification"]["status"], "unverified")
            public = Path(folder) / "dist"; public.mkdir(); (public / "review.json").write_bytes(blob(data))
            with self.assertRaises(DossierError): load_private_path(public / "review.json")
        with self.assertRaises(DossierError): load_private_path("relative-review.json")

    def test_live_fetch_requires_all_source_hashes_and_timestamps(self):
        data = fixture(); data["verification"] = proof(data)
        package = load_live(URL, lambda _: blob(data))
        self.assertEqual(package["verification"]["status"], "current")
        self.assertEqual(package["origin"], "http://127.0.0.1:4173")
        self.assertFalse(package["dossier"]["approval"])
        self.assertEqual(package["dossier"]["variants"][0]["identity"]["mappingStatus"], "unconfirmed")

    def test_envelope_matches_the_same_dossier_schema(self):
        data = fixture(); package = {"dossier": data, "verification": proof(data)}
        self.assertEqual(load_live(URL, lambda _: blob(package))["verification"]["status"], "current")
        self.assertEqual(load_snapshot_bytes(blob(package))["verification"]["status"], "unverified")

    def test_stale_missing_and_inconsistent_proofs_never_become_current(self):
        for mutation in ["actualHash", "expectedHash", "status", "verifiedAt", "missing", "overall"]:
            with self.subTest(mutation=mutation):
                data = fixture(); data["verification"] = proof(data)
                if mutation in {"actualHash", "expectedHash"}: data["verification"]["sources"][0][mutation] = "c" * 64
                elif mutation == "status": data["verification"]["sources"][0][mutation] = "stale"
                elif mutation == "verifiedAt": data["verification"]["sources"][0][mutation] = "not-a-time"
                elif mutation == "missing": data["verification"]["sources"].pop()
                else: data["verification"]["status"] = "requires-recheck"
                self.assertEqual(load_live(URL, lambda _: blob(data))["verification"]["status"], "requires-recheck")

    def test_duplicate_api_proofs_are_rejected(self):
        data = fixture(); data["verification"] = proof(data)
        data["verification"]["sources"].append(copy.deepcopy(data["verification"]["sources"][0]))
        with self.assertRaises(DossierError): load_live(URL, lambda _: blob(data))

    def test_historical_evidence_hash_flags_the_dossier_for_recheck(self):
        data = fixture(); data["variants"][0]["specificationItems"][0]["evidence"][0]["sha256"] = "c" * 64
        data["verification"] = proof(data)
        package = load_live(URL, lambda _: blob(data))
        self.assertEqual(package["verification"]["status"], "requires-recheck")
        self.assertEqual(package["evidenceIssues"][0]["recordId"], "fictional-assay")

    def test_only_exact_loopback_api_urls_can_be_fetched(self):
        for url in ["https://example.org" + API_PATH, "http://127.0.0.1.evil/" + API_PATH,
                    "http://localhost:4173/private", "http://user:secret@localhost:4173" + API_PATH,
                    URL + "?path=private", URL + "#fragment", "file:///private/review.json", "http://localhost:99999" + API_PATH]:
            with self.subTest(url=url):
                called = []
                with self.assertRaises(DossierError): load_live(url, lambda _: called.append(True))
                self.assertEqual(called, [])
        self.assertEqual(validate_local_url(URL).hostname, "127.0.0.1")

    def test_redirects_are_rejected_without_following(self):
        with self.assertRaises(DossierError):
            _NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://example.org/private")

    def test_input_limit_utf8_duplicate_keys_and_nonfinite_json(self):
        for data in [b"x" * (MAX_BYTES + 1), b"\xff", b'{"version":1,"version":1}', b'{"x":NaN}', b'{"x":1e999}']:
            with self.subTest(data_length=len(data)):
                with self.assertRaises(DossierError): load_snapshot_bytes(data)

    def test_approval_identity_unknown_source_and_bad_numeric_fields_rejected(self):
        mutations = [lambda d: d.update(approval=True), lambda d: d.update(version=2),
                     lambda d: d["variants"][0]["identity"].update(mappingStatus="confirmed"),
                     lambda d: d["variants"][0]["validationRows"][0]["evidence"][0].update(documentId="unknown"),
                     lambda d: d["variants"][0]["validationRows"][0]["result"].update(value=True),
                     lambda d: d["variants"][0]["validationRows"][0]["result"].update(value="ND"),
                     lambda d: d["variants"][0]["validationRows"][0]["evidence"][0].update(page=0)]
        for mutation in mutations:
            data = fixture(); mutation(data)
            with self.assertRaises(DossierError): validate_dossier(data)

    def test_variant_specific_criteria_are_not_interchanged(self):
        variants = fixture()["variants"]
        self.assertEqual([compare_validation(row)["status"] for row in variants[0]["validationRows"][:3]], ["outside-entered-criterion"] * 3)
        self.assertEqual([compare_validation(row)["status"] for row in variants[1]["validationRows"][:3]], ["within-entered-criterion"] * 3)
        for variant in variants:
            self.assertEqual(compare_validation(variant["validationRows"][3])["status"], "criterion-unconfirmed")

    def test_conflicting_precision_is_not_passed_even_when_both_limits_are_met(self):
        row = fixture()["variants"][0]["validationRows"][2]
        row.update(result={"value": 1.2}, criterionConflict=True)
        for limit in [2, 5]:
            row["criterion"]["max"] = limit
            comparison = compare_validation(row)
            self.assertEqual(comparison["status"], "criterion-conflict")
            self.assertFalse(comparison["approval"])
            self.assertTrue(comparison["reviewOnly"])

    def test_r_is_not_relabelled_or_converted_to_r_squared(self):
        row = fixture()["variants"][0]["validationRows"][0]; before = copy.deepcopy(row)
        self.assertEqual(compare_validation(row)["status"], "outside-entered-criterion")
        self.assertEqual(row, before); self.assertEqual(row["metric"], "R"); self.assertEqual(row["result"]["value"], .9984)

    def test_summary_range_is_compared_as_the_whole_range_and_scope_is_preserved(self):
        row = fixture()["variants"][0]["validationRows"][1]
        self.assertEqual(compare_validation(row)["status"], "outside-entered-criterion")
        self.assertEqual(row["resultScope"], "summary")
        row["resultScope"] = "detail-individual"
        self.assertEqual(compare_validation(row)["status"], "outside-entered-criterion")

    def test_missing_results_qualifiers_and_missing_bounds_stay_unconfirmed(self):
        row = fixture()["variants"][0]["validationRows"][0]
        row["result"] = {"text": "ND"}; self.assertEqual(compare_validation(row)["status"], "result-missing")
        row["criterion"] = {"rule": "qualitative", "text": "No interference"}
        self.assertEqual(compare_validation(row)["status"], "qualitative-record")
        row["criterion"] = {"rule": "gte"}; row["result"] = {"value": .99}
        self.assertEqual(compare_validation(row)["status"], "criterion-unconfirmed")

    def test_app_route_returns_before_the_example_product_sidebar(self):
        tree = ast.parse((ROOT / "app.py").read_text())
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
        branch = next(node for node in ast.walk(main) if isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                      and any(isinstance(term, ast.Constant) and term.value == "sokcheong_review" for term in node.test.comparators))
        self.assertIsInstance(branch.body[-1], ast.Return)
        sidebar = [node.lineno for node in ast.walk(main) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "render_sidebar"]
        self.assertTrue(all(branch.lineno < line for line in sidebar))
        self.assertIn('"key": "sokcheong_review"', (ROOT / "app.py").read_text())


class DossierUI(unittest.TestCase):
    def test_local_snapshot_renders_separated_bilingual_review_without_network(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory(prefix="fictional-vcc-private-") as folder:
            path = Path(folder) / "review.json"; path.write_bytes(blob(fixture()))
            with patch.dict(os.environ, {"VCC_METHOD_REVIEW_PATH": str(path), "VCC_NORA_REVIEW_URL": ""}):
                for language in ["ko", "en"]:
                    with self.subTest(language=language):
                        app = AppTest.from_string(f"from sokcheong_review_ui import render\nrender('{language}')\nimport streamlit as st\nst.json(sorted(st.session_state.keys()))")
                        app.run(timeout=20)
                        self.assertEqual(len(app.exception), 0, [exception.message for exception in app.exception])
                        text = "\n".join(str(item.value) for group in [app.markdown, app.caption, app.warning, app.info] for item in group)
                        self.assertNotIn("Naltrexone", text)
                        self.assertIn("미확인" if language == "ko" else "unconfirmed", text)
                        self.assertNotIn("개별 9회" if language == "ko" else "nine individual measurements", text)
                        app.selectbox(key="sokcheong_method_review_care_validation_row").set_value("accuracy").run(timeout=30)
                        self.assertEqual(len(app.exception), 0)
                        detail = "\n".join(str(item.value) for item in app.markdown)
                        self.assertIn("개별 9회" if language == "ko" else "nine individual measurements", detail)
                        self.assertIn("검토자의 해석" if language == "ko" else "Reviewer interpretation", text)
                        self.assertIn("제품 허용기준" if language == "ko" else "Product acceptance criterion", text)
                        self.assertIn("이 행의 MV 기준" if language == "ko" else "MV criterion for this row", text)
                        state_keys = json.loads(app.json[-1].value)
                        self.assertTrue(state_keys)
                        self.assertTrue(all(key.startswith("sokcheong_method_review_") for key in state_keys))

    def test_real_entrypoint_routes_to_the_isolated_dossier(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory(prefix="fictional-vcc-private-") as folder:
            path = Path(folder) / "review.json"; path.write_bytes(blob(fixture()))
            with patch.dict(os.environ, {"VCC_METHOD_REVIEW_PATH": str(path), "VCC_NORA_REVIEW_URL": ""}):
                app = AppTest.from_file(str(ROOT / "streamlit_app.py"))
                app.query_params.update({"enter": "1", "page": "sokcheong_review", "lang": "ko"})
                app.run(timeout=60)
                self.assertEqual(len(app.exception), 0, [error.message for error in app.exception])
                text = "\n".join(str(item.value) for group in [app.markdown, app.caption, app.warning, app.info, app.subheader] for item in group)
                self.assertIn("가상 review dossier", text)
                self.assertNotIn("Naltrexone", text)

    def test_uploaded_dossier_text_cannot_create_remote_markdown_embeds(self):
        from streamlit.testing.v1 import AppTest
        data = fixture(); data["summary"] = bi("![private](https://example.org/unwanted-image.png)")
        with tempfile.TemporaryDirectory(prefix="fictional-vcc-private-") as folder:
            path = Path(folder) / "review.json"; path.write_bytes(blob(data))
            with patch.dict(os.environ, {"VCC_METHOD_REVIEW_PATH": str(path), "VCC_NORA_REVIEW_URL": ""}):
                app = AppTest.from_string("from sokcheong_review_ui import render\nrender('en')").run(timeout=20)
                self.assertEqual(len(app.exception), 0)
                text = "\n".join(str(item.value) for item in app.markdown)
                self.assertIn(r"\!\[private\]", text)
                self.assertEqual(len(app.get("imgs")), 0)

    def test_live_view_has_local_source_links_and_variant_specific_limits(self):
        from streamlit.testing.v1 import AppTest
        data = fixture(); data["verification"] = proof(data)
        package = load_live(URL, lambda _: blob(data))
        with patch.dict(os.environ, {"VCC_METHOD_REVIEW_PATH": "", "VCC_NORA_REVIEW_URL": URL}), patch("sokcheong_review_ui.load_live", return_value=package):
            app = AppTest.from_string("from sokcheong_review_ui import render\nrender('en')").run(timeout=20)
            self.assertEqual(len(app.exception), 0)
            self.assertTrue(any("Sources 2/2 verified" in item.value for item in app.info))
            local_links = [item for item in app.get("link_button") if str(getattr(item, "url", "")).startswith("http://127.0.0.1:4173/")]
            self.assertTrue(local_links)
            self.assertTrue(all("/api/work-materials/fictional-care/file#page=2" in item.url for item in local_links))
            text = "\n".join(str(item.value) for item in app.markdown)
            self.assertIn("98 – 102", text)
            app.radio(key="sokcheong_method_review_variant").set_value("cue").run(timeout=20)
            self.assertEqual(len(app.exception), 0)
            text = "\n".join(str(item.value) for item in app.markdown)
            self.assertIn("90 – 110", text)
            self.assertNotIn("98 – 102", text)
            self.assertTrue(any("product-name mapping" in item.value for item in app.warning))

    def test_session_note_survives_language_change_in_the_real_entrypoint(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory(prefix="fictional-vcc-private-") as folder:
            path = Path(folder) / "review.json"; path.write_bytes(blob(fixture()))
            with patch.dict(os.environ, {"VCC_METHOD_REVIEW_PATH": str(path), "VCC_NORA_REVIEW_URL": ""}):
                app = AppTest.from_file(str(ROOT / "streamlit_app.py"))
                app.query_params.update({"enter": "1", "page": "sokcheong_review", "lang": "ko"})
                app.run(timeout=60)
                self.assertEqual(len(app.exception), 0)
                app.text_area[0].input("가상 검토자의 원문 메모 / unchanged user text").run(timeout=30)
                app.query_params["lang"] = "en"
                app.run(timeout=60)
                self.assertEqual(len(app.exception), 0)
                self.assertEqual(app.text_area[0].value, "가상 검토자의 원문 메모 / unchanged user text")

    def test_nonmenthol_summary_range_does_not_inherit_a_mean_or_nine_measurement_claim(self):
        from streamlit.testing.v1 import AppTest
        data = fixture()
        for variant in data["variants"]:
            row = variant["validationRows"][1]
            row["analyte"] = "Fictional non-menthol analyte"
            row["group"] = "botanical-marker"
            row["note"] = {"ko": "가상 자료의 집계 방식은 미확인입니다.", "en": "Aggregation in the fictional source is unconfirmed."}
            variant["validationRows"] = [row]
        with tempfile.TemporaryDirectory(prefix="fictional-vcc-private-") as folder:
            path = Path(folder) / "review.json"; path.write_bytes(blob(data))
            with patch.dict(os.environ, {"VCC_METHOD_REVIEW_PATH": str(path), "VCC_NORA_REVIEW_URL": ""}):
                for language in ["ko", "en"]:
                    app = AppTest.from_string(f"from sokcheong_review_ui import render\nrender('{language}')").run(timeout=20)
                    self.assertEqual(len(app.exception), 0)
                    text = "\n".join(str(item.value) for group in [app.markdown, app.caption, app.warning, app.info] for item in group)
                    self.assertNotIn("개별 9회", text)
                    self.assertNotIn("nine individual measurements", text)
                    self.assertNotIn("concentration-level means", text)
                    self.assertIn("집계 방식은 미확인" if language == "ko" else "Aggregation in the fictional source is unconfirmed", text)
                    if language == "ko":
                        self.assertTrue(any("정확성" in item.value for item in app.subheader))
                        self.assertTrue(any("생약 지표성분" in item.value for item in app.caption))

    def test_unconfigured_view_gives_setup_and_upload_option_without_seeding_results(self):
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ, {"VCC_METHOD_REVIEW_PATH": "", "VCC_NORA_REVIEW_URL": ""}):
            app = AppTest.from_string("from sokcheong_review_ui import render\nrender('ko')").run(timeout=20)
            self.assertEqual(len(app.exception), 0)
            self.assertIn("연결 설정이 없습니다", app.info[0].value)
            self.assertEqual(len(app.subheader), 0)


class CompactDashboardTests(unittest.TestCase):
    def test_summary_statistics_exclude_detail_and_do_not_resolve_conflicts(self):
        from sokcheong_review_ui import _dashboard_stats
        data = fixture()["variants"][0]; before = copy.deepcopy(data)
        data["validationRows"][2].update(result={"value":1},criterionConflict=True)
        data["validationRows"].append({**copy.deepcopy(data["validationRows"][0]),"id":"detail-outside","resultScope":"detail-individual"})
        stats = _dashboard_stats(data)
        self.assertEqual(stats,{"rows":3,"numeric":3,"within":1,"outside":2,"qualitative":0,"unassessed":0,"conflicts":1})
        self.assertEqual(data["validationRows"][2]["criterionConflict"],True)
        self.assertEqual(before["validationRows"][0],data["validationRows"][0])

    def test_heatmap_is_summary_only_and_escapes_untrusted_labels(self):
        from sokcheong_review_ui import _heatmap_html
        data=fixture()["variants"][0]
        data["validationRows"][0]["analyte"]='<img src="https://example.org/private" onerror="alert(1)">'
        data["validationRows"][-1]["analyte"]="Detail-only analyte"
        html=_heatmap_html(data,"en")
        self.assertIn("&lt;img",html);self.assertNotIn('<img src=',html)
        self.assertNotIn("Detail-only analyte",html)
        self.assertIn("97.5",html);self.assertIn("100.4",html);self.assertIn("98",html);self.assertIn("102",html)

    def test_row_local_plot_keeps_own_units_and_does_not_invent_missing_criteria(self):
        from sokcheong_review_ui import _row_plot_html
        row=fixture()["variants"][0]["validationRows"][0];before=copy.deepcopy(row)
        self.assertIn(" / R / ",_row_plot_html(row,"en"));self.assertEqual(row,before)
        row["metric"]="R2";self.assertIn(" / R2 / ",_row_plot_html(row,"en"))
        row["criterion"]=None;self.assertEqual(_row_plot_html(row,"en"),"")
        row["criterion"]={"rule":"between","min":90,"max":110};row["result"]={"min":102,"max":95};self.assertEqual(_row_plot_html(row,"en"),"")
        row["criterion"]={"rule":"qualitative","text":"Observed"};self.assertEqual(_row_plot_html(row,"en"),"")
        row["criterion"]={"rule":"gte","min":.99};row["result"]={"value":2};self.assertEqual(_row_plot_html(row,"en"),"")
        row.update(metric="%",criterion={"rule":"between","min":-1e308,"max":1e308},result={"value":0})
        self.assertEqual(_row_plot_html(row,"en"),"")
        row.update(metric="R",criterion={"rule":"gte","min":.99,"max":1e308},result={"value":.995})
        self.assertIn("<svg",_row_plot_html(row,"en"))
        row.update(metric="%RSD",criterion={"rule":"lte","max":3,"min":-1e308},result={"value":1})
        self.assertIn("<svg",_row_plot_html(row,"en"))
        row["criterion"]={"rule":"lte","max":-1};self.assertEqual(_row_plot_html(row,"en"),"")

    def test_valid_empty_sections_stay_unconfirmed_without_selection_errors(self):
        from streamlit.testing.v1 import AppTest
        data=fixture()
        for variant in data["variants"]:
            for field in ["specificationItems","validationRows","interpretation","questions"]: variant[field]=[]
        with tempfile.TemporaryDirectory(prefix="fictional-vcc-private-") as folder:
            path=Path(folder)/"review.json";path.write_bytes(blob(data))
            with patch.dict(os.environ,{"VCC_METHOD_REVIEW_PATH":str(path),"VCC_NORA_REVIEW_URL":""}):
                app=AppTest.from_string("from sokcheong_review_ui import render\nrender('en')").run(timeout=30)
                self.assertEqual(len(app.exception),0,[error.message for error in app.exception])
                self.assertEqual([metric.value for metric in app.metric],["0","0","0","0"])
                self.assertEqual(len(app.selectbox),0)
                self.assertTrue(any("No validation results supplied" in item.value for item in app.caption))

    def test_graphic_dashboard_is_first_with_bounded_tables_and_closed_details(self):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory(prefix="fictional-vcc-private-") as folder:
            path=Path(folder)/"review.json";path.write_bytes(blob(fixture()))
            with patch.dict(os.environ,{"VCC_METHOD_REVIEW_PATH":str(path),"VCC_NORA_REVIEW_URL":""}):
                app=AppTest.from_string("from sokcheong_review_ui import render\nrender('en')").run(timeout=30)
                self.assertEqual(len(app.exception),0,[error.message for error in app.exception])
                self.assertEqual(app.get("tab")[0].label,"At a glance")
                self.assertEqual([metric.value for metric in app.metric],["3","3","0","0"])
                self.assertEqual(len(app.dataframe),4)
                self.assertTrue(any("<svg" in item.value for item in app.markdown))
                self.assertTrue(all(not item.proto.expanded for item in app.expander))


if __name__ == "__main__":
    unittest.main()
