"""Synthetic source-separated comparison and replay regressions."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
import json
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from streamlit.testing.v1 import AppTest
from document_comparison_ui import comparison_rows


def render_fixture(report, metrics, data, root_path, lang="ko"):
    import sys, json
    from hashlib import sha256
    import streamlit as st
    sys.path.insert(0, root_path)
    from document_comparison_ui import render
    before = sha256(json.dumps([report, metrics, data], sort_keys=True).encode()).hexdigest()
    render(report, metrics, data, lang, prefix="cmp")
    after = sha256(json.dumps([report, metrics, data], sort_keys=True).encode()).hexdigest()
    st.session_state["qa_inputs_unchanged"] = before == after
    st.session_state["qa_input_hash"] = after


def start_payload(report, metrics, data, lang="ko"):
    return clean(AppTest.from_function(render_fixture, args=(report, metrics, data, str(ROOT), lang), default_timeout=40))


def closed_sources(test, page):
    shown = Counter(block.value for block in page.code)
    closed = Counter()
    for expander in page.expander:
        if not expander.proto.expanded:
            closed.update(block.value for block in expander.code)
    test.assertFalse(shown - closed, "Source text escaped its closed evidence expander")


def cache_probe(root_path):
    import sys
    from copy import deepcopy
    import streamlit as st
    sys.path.insert(0, root_path)
    from document_insights import analyse_units
    from unittest.mock import patch
    import ctd_review_ui
    source = st.text_input("Source wording", "Product name: Aurora", key="qa_source")
    scope = st.selectbox("Scope", ["quality", "full"], key="qa_scope")
    st.radio("Display language", ["ko", "en"], key="qa_lang")
    build = st.text_input("Analysis build", ctd_review_ui.ANALYSIS_BUILD, key="qa_build")
    records = [{"file_id": "fixture", "name": "fixture.txt", "result": analyse_units([{"text": source, "location": "Line 1"}])}]
    before = deepcopy(records)
    with patch.object(ctd_review_ui, "ANALYSIS_BUILD", build):
        result = ctd_review_ui._analysis(records, scope)
    st.session_state["qa_signature"] = result["signature"]
    st.session_state["qa_cached_id"] = id(result)
    st.session_state["qa_unchanged"] = before == records


def clear_probe(root_path):
    import sys
    import streamlit as st
    sys.path.insert(0, root_path)
    from ctd_review_ui import STATE_KEY, _clear
    from document_comparison_ui import CHOICES_KEY
    if "qa_initialized" not in st.session_state:
        st.session_state["qa_initialized"] = True
        st.session_state[STATE_KEY] = [{"file_id": "fixture"}]
        st.session_state["_ctd_analysis_cache"] = {"signature": "fixture"}
        st.session_state[CHOICES_KEY] = {"fixture": 1}
    st.button("Clear analysis", key="qa_clear", on_click=_clear)
    st.session_state["qa_clear_done"] = not any(key in st.session_state for key in (STATE_KEY, "_ctd_analysis_cache", CHOICES_KEY))


def guide_probe(root_path):
    import sys
    import streamlit as st
    sys.path.insert(0, root_path)
    import app
    from validation_extension import apply_validation_extension
    from analytical_workspace_ui import apply_analytical_workspace
    from evidence_workbench_ui import apply_evidence_workbench
    from vcc_feature_guide import render
    apply_validation_extension(app)
    apply_analytical_workspace(app)
    apply_evidence_workbench(app)
    def navigate(page):
        app.go_to_page(page)
        st.session_state["qa_navigation_count"] = st.session_state.get("qa_navigation_count", 0) + 1
    render("ko", navigate)


def start():
    script=f'''import sys
import streamlit as st
sys.path.insert(0,{str(ROOT)!r})
from scripts.validate_document_intelligence import record, SOURCE
from ctd_review import build_ctd_review
from ctd_metrics import extract_ctd_metrics
from document_intelligence import build_document_intelligence
from document_comparison_ui import render
records=[record("source-a.txt"),record("source-b.txt",SOURCE.replace("Fixture Tablet","Other Fixture").replace("99.2","98.7"))]
report=build_ctd_review(records,"full")
metrics=extract_ctd_metrics(report["sections"])
data=build_document_intelligence(report,metrics)
render(report,metrics,data,"ko",prefix="cmp")
'''
    return clean(AppTest.from_string(script,default_timeout=40))


def clean(page):
    page.run(timeout=40)
    assert not page.exception,[item.message for item in page.exception]
    return page


class ComparisonChecks(unittest.TestCase):
    def test_unknown_on_both_sides_is_never_a_match(self):
        fields=[("result","결과","Result")]
        self.assertEqual(comparison_rows({}, {}, fields)[0]["status"],"unidentified")
        self.assertEqual(comparison_rows({"result":"0"},{"result":"0"},fields)[0]["status"],"same_wording")
        self.assertEqual(comparison_rows({"result":"ND"},{"result":"0"},fields)[0]["status"],"different_wording")

    def test_identity_domains_and_replay_are_working(self):
        page=start()
        html="\n".join(item.proto.body for item in page.get("html"))
        self.assertIn("Fixture Tablet",html)
        self.assertIn("Other Fixture",html)
        self.assertIn("different_wording",html)
        for domain in ["quality","nonclinical","resolution"]:
            page.radio(key="cmp_domain").set_value(domain)
            clean(page)
            self.assertTrue(page.selectbox)
            if domain=="quality":
                page.radio(key="cmp_entity").set_value("product")
                clean(page)
                html="\n".join(item.proto.body for item in page.get("html"))
                self.assertIn("99.2",html)
                self.assertIn("98.7",html)
            self.assertTrue(all(not item.proto.expanded for item in page.expander))
        page.button(key="cmp_replay_button").click()
        clean(page)
        self.assertEqual(page.session_state["cmp_replay"],1)

    def test_comparison_never_renders_unescaped_source_html(self):
        from document_comparison_ui import _board
        rows=comparison_rows({"test":"<img src=x onerror=bad()>"},{"test":"safe"},[("test","시험","Test")])
        output=_board(rows,"ko")
        self.assertNotIn("<img",output)
        self.assertIn("&lt;img",output)

    def test_absent_values_qualifiers_and_scope_remain_source_separated(self):
        a = {"test": "Assay", "result": "0", "criterion": "", "timepoint": "Initial", "basis": "dry", "unit": "%"}
        b = {"test": "Water", "result": "ND", "criterion": "≤1%", "timepoint": "3M", "basis": "product", "unit": "ppm"}
        saved = deepcopy((a, b))
        rows = comparison_rows(a, b, [(key, key, key) for key in ("test", "result", "criterion", "timepoint", "basis", "unit")])
        self.assertEqual((a, b), saved)
        self.assertEqual(rows[1]["left"], "0")
        self.assertEqual(rows[1]["right"], "ND")
        self.assertEqual(rows[2]["status"], "unidentified")
        self.assertTrue(all(row["status"] != "same_wording" for row in rows))

    def test_document_choices_all_entities_and_source_drawers(self):
        page = start()
        docs = [box for box in page.selectbox if box.key.endswith("_document")]
        first, second = docs[0].value, docs[1].value
        docs[1].set_value(first)
        clean(page)
        self.assertTrue(any("같은 문서" in item.value for item in page.caption))
        next(box for box in page.selectbox if box.key.endswith("right_document")).set_value(second)
        page.radio(key="cmp_domain").set_value("quality")
        clean(page)
        for entity in ("substance", "product", "unassigned"):
            page.radio(key="cmp_entity").set_value(entity)
            clean(page)
            closed_sources(self, page)
        self.assertTrue(page.info)

    def test_domain_and_entity_changes_keep_the_selected_quality_record(self):
        page = start()
        page.radio(key="cmp_domain").set_value("quality")
        clean(page)
        page.radio(key="cmp_entity").set_value("product")
        clean(page)
        next(box for box in page.selectbox if box.key.startswith("cmp_quality_left_")).set_value(1)
        clean(page)
        page.radio(key="cmp_domain").set_value("nonclinical")
        clean(page)
        page.radio(key="cmp_domain").set_value("quality")
        clean(page)
        self.assertEqual(page.radio(key="cmp_entity").value, "product")
        self.assertEqual(next(box for box in page.selectbox if box.key.startswith("cmp_quality_left_")).value, 1)
        page.radio(key="cmp_entity").set_value("substance")
        clean(page)
        page.radio(key="cmp_entity").set_value("product")
        clean(page)
        self.assertEqual(next(box for box in page.selectbox if box.key.startswith("cmp_quality_left_")).value, 1)

    def test_replay_keeps_selection_and_uses_reduced_motion_guard(self):
        page = start()
        page.radio(key="cmp_domain").set_value("quality")
        clean(page)
        page.radio(key="cmp_entity").set_value("product")
        clean(page)
        next(box for box in page.selectbox if box.key.startswith("cmp_quality_left_")).set_value(1)
        clean(page)
        values = [(box.key, box.value) for box in page.selectbox]
        page.button(key="cmp_replay_button").click()
        clean(page)
        self.assertEqual(values, [(box.key, box.value) for box in page.selectbox])
        html = "\n".join(item.proto.body for item in page.get("html"))
        self.assertIn("@media(prefers-reduced-motion:no-preference)", html)
        self.assertIn("vcc-compare-reveal-1", html)
        closed_sources(self, page)

    def test_timeline_does_not_scale_different_reporting_bases(self):
        from ctd_visuals import observation_timeline
        base = {"record_kind": "timepoint_observation", "document_id": "a", "source_ref": {"table": 1}, "test": "Assay", "batch": "A", "unit": "%"}
        rows = [{**base, "timepoint": "Initial", "result": "90% dry", "value": 90., "basis": "dry"}, {**base, "timepoint": "3M", "result": "90% label", "value": 90., "basis": "label"}]
        output = observation_timeline(rows, rows[0])
        self.assertEqual(output, "")  # one point per basis is not a shared series
        rows.append({**base, "timepoint": "6M", "result": "91% dry", "value": 91., "basis": "dry"})
        output = observation_timeline(rows, rows[0])
        self.assertIn("90% dry", output)
        self.assertIn("91% dry", output)
        self.assertNotIn("90% label", output)

    def test_session_analysis_cache_invalidates_on_source_and_scope_only(self):
        page = clean(AppTest.from_function(cache_probe, args=(str(ROOT),)))
        signature, identity = page.session_state["qa_signature"], page.session_state["qa_cached_id"]
        clean(page)
        self.assertEqual((signature, identity), (page.session_state["qa_signature"], page.session_state["qa_cached_id"]))
        page.radio(key="qa_lang").set_value("en")
        clean(page)
        self.assertEqual(signature, page.session_state["qa_signature"])
        page.selectbox(key="qa_scope").set_value("full")
        clean(page)
        scoped = page.session_state["qa_signature"]
        self.assertNotEqual(signature, scoped)
        page.text_input(key="qa_source").set_value("Product name: Nova")
        clean(page)
        self.assertNotEqual(scoped, page.session_state["qa_signature"])
        self.assertTrue(page.session_state["qa_unchanged"])
        second = clean(AppTest.from_function(cache_probe, args=(str(ROOT),)))
        self.assertEqual(second.text_input(key="qa_source").value, "Product name: Aurora")

    def test_analysis_build_change_invalidates_a_previous_source_cache(self):
        page = clean(AppTest.from_function(cache_probe, args=(str(ROOT),)))
        signature = page.session_state["qa_signature"]
        page.text_input(key="qa_build").set_value(page.text_input(key="qa_build").value + "-next")
        clean(page)
        self.assertNotEqual(signature, page.session_state["qa_signature"])
        self.assertTrue(page.session_state["qa_unchanged"])

    def test_clear_drops_documents_analysis_and_durable_comparison_choices(self):
        page = clean(AppTest.from_function(clear_probe, args=(str(ROOT),)))
        self.assertFalse(page.session_state["qa_clear_done"])
        page.button(key="qa_clear").click()
        clean(page)
        self.assertTrue(page.session_state["qa_clear_done"])
        self.assertEqual(page.session_state["ctd_upload_epoch"], 1)

    def test_feature_guide_covers_all_navigation_and_real_callback(self):
        import app
        from validation_extension import apply_validation_extension
        from analytical_workspace_ui import apply_analytical_workspace
        from evidence_workbench_ui import apply_evidence_workbench
        from vcc_feature_guide import FEATURES, GROUPS
        apply_validation_extension(app)
        apply_analytical_workspace(app)
        apply_evidence_workbench(app)
        self.assertEqual(len(FEATURES), 18)
        self.assertEqual(set(FEATURES), {item["key"] for item in app.NAV_ITEMS})
        page = clean(AppTest.from_function(guide_probe, args=(str(ROOT),)))
        seen = []
        for group in GROUPS:
            page.radio(key="vcc_guide_group").set_value(group)
            clean(page)
            options = [key for key, item in FEATURES.items() if item[0] == group]
            for feature in options:
                page.selectbox(key="vcc_guide_feature_" + group).set_value(feature)
                clean(page)
                self.assertEqual(page.selectbox(key="vcc_guide_feature_" + group).value, feature)
                seen.append(feature)
        self.assertEqual(set(seen), set(FEATURES))
        page.button(key="vcc_guide_open").click()
        clean(page)
        route = page.query_params["page"]
        self.assertEqual(route, [seen[-1]] if isinstance(route, list) else seen[-1])
        self.assertEqual(page.session_state["active_page"], seen[-1])
        self.assertEqual(page.session_state["qa_navigation_count"], 1)
        self.assertIn("@media(prefers-reduced-motion:no-preference)", "\n".join(item.proto.body for item in page.get("html")))

    def test_bilingual_render_replay_and_inputs_are_immutable(self):
        from scripts.validate_document_intelligence import record, SOURCE
        from ctd_review import build_ctd_review
        from ctd_metrics import extract_ctd_metrics
        from document_intelligence import build_document_intelligence
        records = [record("a.txt"), record("b.txt", SOURCE.replace("Fixture Tablet", "Other Fixture"))]
        report = build_ctd_review(records, "full")
        metrics = extract_ctd_metrics(report["sections"])
        data = build_document_intelligence(report, metrics)
        original = deepcopy((report, metrics, data))
        for lang in ("ko", "en"):
            page = start_payload(report, metrics, data, lang)
            for domain in ("identity", "quality", "nonclinical", "resolution"):
                page.radio(key="cmp_domain").set_value(domain)
                clean(page)
                self.assertTrue(page.session_state["qa_inputs_unchanged"])
                closed_sources(self, page)
            page.button(key="cmp_replay_button").click()
            clean(page)
            self.assertTrue(page.session_state["qa_inputs_unchanged"])
            self.assertEqual((report, metrics, data), original)

    def test_fewer_than_two_documents_is_an_explicit_empty_state(self):
        for documents in ([], [{"id": "a", "name": "a.txt"}]):
            page = start_payload({"documents": documents}, [], {}, "en")
            self.assertTrue(page.info)
            self.assertFalse(page.radio)
            self.assertTrue(page.session_state["qa_inputs_unchanged"])


if __name__=="__main__":
    unittest.main(verbosity=2)
