"""Compact API/DP board events, source isolation and initially closed detail.

AppTest exercises the exact V2 event payload accepted by the backend. Actual
pointer/keyboard rendering is verified separately in the browser.
"""
from collections import Counter
from copy import deepcopy
from html import escape
import json
from pathlib import Path
import sys
import unittest

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_test_catalog import build_test_catalog

PREFIX = "compact_check"
LONG = "Full fictional criterion\n" + "A" * 2200 + "\nFinal source limit ≤ 0.125 mg"


def control(key, row, *, entity="product", test="Assay", criterion="95–105", result="99", batch="B1", **extra):
    return {"id": key, "document_id": "synthetic", "document_name": "synthetic.pdf", "entity": entity,
            "test": test, "criterion": criterion, "result": result, "batch": batch, "unit": "%", "basis": "label_claim",
            "method": "Fictional method", "comparison": "unassessed", "evidence_status": "result_reported",
            "source_ref": {"format": "pdf", "page": 1, "table": 1, "row": row, "result_cell": 3 if batch == "B1" else 4},
            "location": f"Page 1 / table 1 / row {row}", "excerpt": f"Fictional source row {row}", **extra}


def fixture():
    return {"controls": [control("api-b1", 1, entity="substance", basis="dry_basis"),
                         control("api-b2", 1, entity="substance", basis="dry_basis", batch="B2", result="98.4"),
                         control("dp-b1", 2), control("water", 3, entity="substance", test="Water", criterion="NMT 1.0", result=0),
                         control("identity", 4, test="Identification", criterion="Conforms", result="ND"),
                         control("long", 5, test="Unmapped test name", criterion=LONG),
                         control("unassigned", 6, entity="unassigned", test="Unresolved source role", criterion="", result="", source_ref={})]}


def start(data=None, *, motion=True, lang="ko"):
    page = AppTest.from_string("""
import streamlit as st
from ctd_test_catalog_ui import render
render(st.session_state['quality'], st.session_state['language'], prefix='compact_check')
""", default_timeout=40)
    page.session_state["quality"] = deepcopy(data if data is not None else fixture())
    page.session_state["language"] = lang
    page.session_state["vcc_motion_preference"] = motion
    return clean(page)


def clean(page):
    page.run()
    assert not page.exception, [error.message for error in page.exception]
    return page


def payload(page):
    return json.loads(page.get("bidi_component")[0].proto.json)


def table(page):
    return next(frame for frame in page.dataframe if frame.key and frame.key.startswith(PREFIX + "_table_"))


def html(page):
    return "\n".join(element.proto.body for element in page.get("html"))


def pick(page, cell_id, context=None):
    page.session_state[page.session_state[PREFIX + "_board_key"]] = {"pick": {"context": context or table(page).key, "cell_id": cell_id}}
    return clean(page)


def choose_table(page, index):
    page.session_state[table(page).key] = {"selection": {"cells": [[index, "시험항목"]]}}
    return clean(page)


def all_sources_closed(case, page):
    remaining = Counter(block.value for block in page.code)
    covered = Counter()
    for expander in page.expander:
        if not expander.proto.expanded:
            covered.update(block.value for block in expander.code)
    case.assertFalse(remaining - covered)


class CompactBoardUI(unittest.TestCase):
    def test_default_board_keeps_both_scopes_bounded_and_full_sources_closed(self):
        page = start(); data = payload(page)
        self.assertLessEqual(len(data["rows"]), 10)
        self.assertTrue(all(set(row["cells"]) == {"substance", "product"} for row in data["rows"]))
        self.assertEqual(data["totals"], {"substance": 2, "product": 3})
        self.assertEqual(data["unassigned"]["entries"], 1)
        self.assertIsNone(page.session_state[PREFIX + "_selected_id"])
        self.assertNotIn('class="ctdcatalog-item"', html(page))
        self.assertNotIn(escape(LONG), html(page))
        self.assertIn(LONG, table(page).value["시험기준"].tolist())
        self.assertTrue(all(not item.proto.expanded for item in page.expander))

    def test_board_pick_selects_exact_batches_and_keeps_literal_detail_closed(self):
        page = pick(start(), "assay|substance")
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["api-b1", "api-b2"])
        self.assertIn('class="vcc-evidence-flow"', html(page))
        detail = next(e for e in page.expander if e.label == "기준·시험법·원문 상세")
        self.assertFalse(detail.proto.expanded)
        self.assertTrue(any("Fictional source row 1" == code.value for code in page.code))
        all_sources_closed(self, page)

    def test_selected_long_criterion_remains_complete_in_closed_source_detail(self):
        page = pick(start(), "other|product")
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["long"])
        self.assertIn(escape(LONG), html(page))
        self.assertEqual(page.session_state["quality"]["controls"][5]["criterion"], LONG)
        self.assertFalse(next(e for e in page.expander if e.label == "기준·시험법·원문 상세").proto.expanded)

    def test_board_table_board_table_route_preserves_current_source_identity(self):
        page = choose_table(start(), 0)
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["api-b1", "api-b2"])
        pick(page, "assay|product")
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["dp-b1"])
        choose_table(page, 2)
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["water"])
        pick(page, "identity|product")
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["identity"])

    def test_repeated_rerun_and_cleared_table_do_not_replay_a_board_pick(self):
        page = pick(start(), "assay|product")
        clean(page)
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["dp-b1"])
        choose_table(page, 2)
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["water"])
        # A cleared dataframe event is distinct from re-selecting the old board
        # cell. AppTest does not execute frontend JavaScript, so express that
        # clear event explicitly rather than assume its injected table state.
        page.session_state[table(page).key] = {"selection": {"rows": [], "cells": []}}
        clean(page)
        self.assertIsNone(page.session_state[PREFIX + "_selected_id"])

    def test_unknown_empty_and_stale_context_events_are_rejected(self):
        for cell_id, context in (("nonexistent|product", None), ("water|product", None), ("assay|product", "stale-table-context")):
            with self.subTest(cell_id=cell_id, context=context):
                page = pick(start(), cell_id, context)
                self.assertIsNone(page.session_state[PREFIX + "_selected_id"])
                self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], [])

    def test_unassigned_scope_stays_selectable_without_becoming_product_or_api(self):
        page = pick(start(), "unassigned|unassigned")
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["unassigned"])
        self.assertIn("위치 미연결", html(page))
        self.assertEqual(page.session_state["quality"]["controls"][-1]["entity"], "unassigned")
        self.assertNotIn('class="vcc-pair"', html(page))

    def test_scope_and_document_changes_clear_old_indices_and_board_picks(self):
        page = pick(start(), "assay|product")
        scope = next(item for item in page.get("button_group") if item.key.startswith(PREFIX + "_scope_"))
        page.session_state[scope.key] = "substance"; clean(page)
        self.assertIsNone(page.session_state[PREFIX + "_selected_id"])
        self.assertEqual(payload(page)["totals"]["product"], 0)
        pick(page, "assay|substance")
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["api-b1", "api-b2"])
        other = fixture()
        for record in other["controls"]:
            record["document_id"] = "replacement-document"
        page.session_state["quality"] = other; clean(page)
        self.assertIsNone(page.session_state[PREFIX + "_selected_id"])

    def test_source_value_update_changes_event_context_even_when_entry_id_is_stable(self):
        page = pick(start(), "assay|product")
        old_context = table(page).key
        updated = fixture(); updated["controls"][2]["result"] = "88"
        page.session_state["quality"] = updated; clean(page)
        self.assertNotEqual(table(page).key, old_context)
        pick(page, "assay|product", old_context)
        self.assertIsNone(page.session_state[PREFIX + "_selected_id"])
        self.assertEqual(page.session_state["quality"]["controls"][2]["result"], "88")

    def test_search_selects_late_source_without_exposing_full_list_by_default(self):
        data = {"controls": [control(f"r{i}", i + 1, test=f"Unmapped {i}") for i in range(250)]}
        page = start(data)
        self.assertLessEqual(len(payload(page)["rows"]), 10)
        self.assertEqual(len(page.session_state[PREFIX + "_board_entry_ids"]), 250)
        self.assertEqual(payload(page)["totals"]["product"], 250)
        page.text_input[0].set_value("Unmapped 249"); clean(page)
        self.assertEqual(len(table(page).value), 1)
        pick(page, "other|product")
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["r249"])

    def test_distinct_source_variants_remain_individually_selectable(self):
        data = {"controls": [control("v1", 1, criterion="95–105"), control("v2", 2, criterion="96–104", document_id="other-source")]}
        page = pick(start(data), "assay|product")
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["v1"])
        chooser = next(item for item in page.selectbox if item.label == "세부 시험·기준 자료")
        option = build_test_catalog(data["controls"])[1]["id"]
        chooser.set_value(option); clean(page)
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], ["v2"])
        self.assertIn("96–104", html(page))
        self.assertEqual(page.session_state["quality"], data)

    def test_ocr_selected_record_keeps_a_hold_in_the_link_and_detail(self):
        first = control("native", 1)
        second = control("ocr", 1, batch="B2", result_source_ref={"format": "pdf", "page": 1, "ocr": True}, comparison="within")
        page = pick(start({"controls": [first, second]}), "assay|product")
        chooser = next(item for item in page.selectbox if item.label == "배치·시점")
        chooser.set_value(1); clean(page)
        self.assertIn("대조 필요", html(page))
        self.assertIn('data-state="hold"', html(page))
        self.assertNotIn("기준 범위 안 · 수치 대조", html(page))
        self.assertEqual(page.session_state["quality"]["controls"][1]["comparison"], "within")

    def test_plans_and_ocr_never_promote_to_positive_comparison(self):
        for extra in ({"status": "planned"}, {"study_status": "planned_as_stated"}, {"criterion_source_ref": {"ocr": True}}):
            with self.subTest(extra=extra):
                data = {"controls": [control("held", 1, comparison="within", **extra)]}
                page = pick(start(data), "assay|product")
                self.assertNotIn("기준 범위 안 · 수치 대조", html(page))
                if "ocr" not in str(extra):
                    self.assertEqual(payload(page)["rows"][0]["cells"]["product"]["results"], 0)
                    self.assertIn('class="ctd-test-plan"', html(page))
                self.assertEqual(page.session_state["quality"], data)

    def test_motion_toggle_and_missing_numeric_context_reach_the_final_graphics(self):
        data = {"controls": [control("no-context", 1, unit="", basis="")]}
        page = pick(start(data, motion=False), "assay|product")
        self.assertFalse(payload(page)["animate"])
        self.assertEqual(payload(page)["rows"][0]["cells"]["product"]["preview"], "기준 보기")
        self.assertIn("단위·환산기준 확인", html(page))
        self.assertIn('class="vcc-evidence-flow" data-animate="false"', html(page))
        self.assertNotIn('data-animate="true"', html(page))

    def test_empty_replacement_clears_component_and_source_selection(self):
        page = pick(start(), "assay|product")
        page.session_state["quality"] = {"controls": []}; clean(page)
        self.assertEqual(page.session_state[PREFIX + "_selected_record_ids"], [])
        self.assertIsNone(page.session_state[PREFIX + "_selected_id"])
        self.assertNotIn(PREFIX + "_board_key", page.session_state)
        self.assertFalse(page.get("bidi_component"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
