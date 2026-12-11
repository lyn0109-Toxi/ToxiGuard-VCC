"""Exercise the review studio's real Streamlit widgets with synthetic case data.

Run: python scripts/validate_review_studio_ui.py
No business documents, uploads, network services or analytical runs are used.
"""
from __future__ import annotations

from copy import deepcopy
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import tempfile
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import review_case_data as case_data
import review_investigations as investigations
import review_studio_ui as studio


def fixture() -> dict:
    """A self-contained fictional case; reported strings are deliberately opaque."""
    stories = []
    for kind in ("formulation", "impurities", "preparation", "stability"):
        graphic = {"type": "comparison", "items": [
            {"label": "Fixture source A", "value": "ND (original wording)"},
            {"label": "Fixture source B", "value": "<0.7 fixture-unit"},
        ]}
        if kind == "preparation":
            graphic = {"type": "preparation", "items": [
                {"label": "Fixture first step", "detail": "Original preparation wording"},
                {"label": "Fixture next step", "detail": "Unverified nominal calculation"},
            ], "result": "Nominal arithmetic only; no execution record"}
        elif kind == "stability":
            graphic = {"type": "timeline", "items": [
                {"label": "Fixture earlier interval", "value": "Reported", "status": "reported"},
                {"label": "Fixture later interval", "value": None, "status": "unreported"},
            ]}
        stories.append({
            "id": "fixture_" + kind, "kind": kind, "title": "Fixture " + kind,
            "subtitle": "Compare source wording without adopting a current value.",
            "issue_ids": ["fixture-issue-" + kind],
            "facts": [
                {"label": "Original statement A", "value": "ND (original wording)", "source_id": "F01", "location": "Fixture section A"},
                {"label": "Original statement B", "value": "<0.7 fixture-unit", "source_id": "F02", "location": "Fixture table B"},
                {"label": "Qualitative statement", "value": "Conforms (qualitative only)", "source_id": "F01", "location": "Fixture section C"},
            ],
            "hypotheses": [
                {"title": "Fixture copied wording", "mechanism": "A retained text fragment could differ from execution.", "expected_evidence": "Approved version and executed worksheet", "status": "candidate"},
                {"title": "Fixture scope difference", "mechanism": "The source statements may concern different scopes.", "expected_evidence": "Original scope definitions", "status": "candidate"},
                {"title": "Fixture omitted procedure", "mechanism": "An intermediate step might not be recorded.", "expected_evidence": "Contemporaneous preparation record", "status": "candidate"},
            ],
            "checks": [{"question": "Which executed evidence distinguishes these possibilities?", "evidence": "Fixture version and preparation record", "discriminates": "Document text versus actual execution"}],
            "impact": {"known": ["Two source statements differ."], "unknown": ["Actual batch applicability is unverified."], "next_action": "Request the approved method and executed record."},
            "evidence_nodes": [{"label": "Fixture fact", "detail": "Original reported text", "status": "unresolved"}, {"label": "Fixture verification", "detail": "Not yet performed", "status": "pending"}],
            "graphic": graphic, "previews": [],
        })
    return {"schema": 1, "name": "Synthetic review fixture", "case_fingerprint": "fixture-case-version-a",
            "sources": [{"id": "F01", "title": "Synthetic source A"}, {"id": "F02", "title": "Synthetic source B"}],
            "public_sources": [{"id": "F01", "title": "Synthetic source A"}, {"id": "F02", "title": "Synthetic source B"}],
            "stories": stories, "observations": [{"reported_text": "ND (original wording)", "value": None}],
            "issues": [], "methods": [], "calculations": [], "comparisons": [],
            "evidence_graph": {"runs": {}}}


def clean(page: AppTest) -> AppTest:
    page.run(timeout=25)
    if page.exception:
        raise AssertionError([(error.message, error.stack_trace) for error in page.exception])
    return page


def start(data: dict | None = None, lang: str = "ko") -> AppTest:
    payload = fixture() if data is None else data
    source = (f"import sys\nimport streamlit as st\nsys.path.insert(0, {str(ROOT)!r})\n"
              "from review_studio_ui import render\n"
              f"if '_fixture_data' not in st.session_state:\n    st.session_state['_fixture_data'] = {payload!r}\n"
              f"render({lang!r}, data=st.session_state['_fixture_data'])\n")
    return clean(AppTest.from_string(source, default_timeout=25))


def state(page: AppTest) -> dict:
    return page.session_state[studio.STATE_KEY]


def row(page: AppTest, sid: str = "fixture_formulation") -> dict:
    return state(page)["investigations"][sid]


def stage(page: AppTest, number: int) -> None:
    page.button(key=f"rvs_step_{number}").click()
    clean(page)


def submit(page: AppTest, form: str) -> None:
    buttons = [button for button in page.button if button.key and button.key.startswith("FormSubmitter:" + form + "-")]
    if len(buttons) != 1:
        raise AssertionError((form, [button.key for button in page.button]))
    buttons[0].click()
    clean(page)


def html(page: AppTest) -> str:
    return unescape("\n".join(item.proto.body for item in page.get("html")))


def captions(page: AppTest) -> str:
    return "\n".join(item.value for item in page.caption)


def card_body(page: AppTest, heading: str) -> str:
    """Read the named visible card, excluding unrelated expander content."""
    class Cards(HTMLParser):
        def __init__(self):
            super().__init__()
            self.cards, self.heading, self.body = [], [], []
            self.in_article = self.in_heading = self.in_body = False

        def handle_starttag(self, tag, attrs):
            if tag == "article":
                self.in_article, self.heading, self.body = True, [], []
            elif self.in_article and tag == "h3":
                self.in_heading = True
            elif self.in_article and tag == "p":
                self.in_body = True

        def handle_endtag(self, tag):
            if tag == "h3":
                self.in_heading = False
            elif tag == "p":
                self.in_body = False
            elif tag == "article" and self.in_article:
                self.cards.append(("".join(self.heading).strip(), "".join(self.body).strip()))
                self.in_article = False

        def handle_data(self, data):
            if self.in_heading:
                self.heading.append(data)
            elif self.in_body:
                self.body.append(data)

    parsed = Cards()
    for item in page.get("html"):
        parsed.feed(item.proto.body)
    matches = [body for title, body in parsed.cards if title == heading]
    if len(matches) != 1:
        raise AssertionError((heading, parsed.cards))
    return matches[0]


def verify(page: AppTest, outcome: str = "inconclusive", sid: str = "fixture_formulation") -> None:
    stage(page, 2)
    page.text_input(key="rvs_verify_reviewer_" + sid).set_value("Fixture reviewer")
    page.selectbox(key="rvs_verify_outcome_" + sid).set_value(outcome)
    page.text_area(key="rvs_verify_evidence_" + sid).set_value("Fixture record A, revision Z, section Q: execution remains unverified.")
    submit(page, "rvs_verify_form_" + sid)


def impact(page: AppTest, sid: str = "fixture_formulation") -> None:
    stage(page, 3)
    page.text_input(key="rvs_impact_scope_" + sid).set_value("Synthetic document scope only")
    page.text_area(key="rvs_impact_note_" + sid).set_value("The source wording differs; no actual batch disposition was established.")
    page.text_input(key="rvs_impact_reviewer_" + sid).set_value("Fixture reviewer")
    submit(page, "rvs_impact_form_" + sid)


class ReviewStudioChecks(unittest.TestCase):
    def test_global_motion_switch_stops_svg_motion_without_overwriting_local_preference(self):
        from base64 import b64decode
        import xml.etree.ElementTree as ET
        page = start(); stage(page, 1)
        original = deepcopy(row(page))
        def svg_states():
            class Images(HTMLParser):
                def __init__(self): super().__init__(); self.sources=[]
                def handle_starttag(self, tag, attrs):
                    attrs = dict(attrs)
                    if tag=='img' and attrs.get('src','').startswith('data:image/svg+xml;base64,'):
                        self.sources.append(attrs['src'])
            images = Images(); images.feed(html(page))
            return [ET.fromstring(b64decode(value.split(',',1)[1])).attrib['class']
                    for value in images.sources if 'class' in ET.fromstring(b64decode(value.split(',',1)[1])).attrib]
        self.assertIn('rs-animated', svg_states())
        page.session_state['vcc_motion_preference'] = False; clean(page)
        self.assertIn('rs-static', svg_states()); self.assertNotIn('rs-animated', svg_states())
        self.assertTrue(page.session_state['rvs_preferences']['animate'])
        self.assertEqual(row(page), original)
        page.session_state['vcc_motion_preference'] = True; clean(page)
        self.assertIn('rs-animated', svg_states())
        self.assertTrue(page.session_state['rvs_preferences']['animate'])

    def test_impact_save_then_one_click_opens_record_and_retains_saved_values_and_history(self):
        page = start(); original_source = deepcopy(page.session_state['_fixture_data'])
        impact(page)
        saved = deepcopy(row(page))
        self.assertEqual(saved['status'], 'open'); self.assertIsNone(saved['closure'])
        self.assertEqual(saved['impact']['scope'], 'Synthetic document scope only')
        history = deepcopy(saved['history'])
        # One actual widget click after the save must enter the requested step.
        stage(page, 4)
        self.assertEqual(page.session_state['rvs_stage'], 4)
        self.assertEqual(page.button(key='rvs_step_4').proto.type, 'primary')
        self.assertTrue(page.text_area(key='rvs_close_reason_fixture_formulation'))
        self.assertEqual(row(page), saved)
        self.assertEqual(page.session_state['_fixture_data'], original_source)
        clean(page)
        self.assertEqual(row(page)['history'], history)
        stage(page, 3)
        self.assertEqual(page.text_input(key='rvs_impact_scope_fixture_formulation').value, saved['impact']['scope'])
        self.assertEqual(page.text_area(key='rvs_impact_note_fixture_formulation').value, saved['impact']['assessment'])
        self.assertEqual(page.text_input(key='rvs_impact_reviewer_fixture_formulation').value, saved['impact']['reviewer'])
        changed = 'Updated synthetic assessment; no batch disposition established.'
        page.text_area(key='rvs_impact_note_fixture_formulation').set_value(changed)
        submit(page, 'rvs_impact_form_fixture_formulation')
        self.assertEqual(row(page)['impact']['assessment'], changed)
        self.assertEqual(row(page)['history'][:len(history)], history)
        self.assertEqual(len(row(page)['history']), len(history) + 1)
        stage(page, 4)
        self.assertEqual(page.session_state['rvs_stage'], 4)
        self.assertIsNone(row(page)['closure'])

    def test_invalid_impact_callback_preserves_records_and_does_not_create_a_save(self):
        page = start(); stage(page, 3); original = deepcopy(row(page))
        submit(page, 'rvs_impact_form_fixture_formulation')
        self.assertTrue(page.error)
        self.assertEqual(row(page), original)
        self.assertIsNone(row(page)['impact']); self.assertIsNone(row(page)['closure'])
        stage(page, 4)
        self.assertEqual(page.session_state['rvs_stage'], 4)

    def assert_no_runs(self, page: AppTest) -> None:
        self.assertEqual(page.session_state['_fixture_data']["evidence_graph"]["runs"], {})
        for investigation in state(page)["investigations"].values():
            self.assertTrue(investigations.validate_state(investigation))
            self.assertNotIn("runs", investigation)
            self.assertNotIn("actual_run_id", investigation)

    def test_empty_state_and_languages(self):
        for lang, expected in (("ko", "현재 연결된 로컬 검토 사례가 없습니다."), ("en", "No local review case is connected.")):
            with self.subTest(lang=lang):
                page = start({}, lang)
                self.assertIn(expected, [item.value for item in page.info])
                self.assertFalse(any(button.key == "rvs_step_0" for button in page.button))
                self.assertNotIn(studio.STATE_KEY, page.session_state)
                self.assertFalse(page.error)
        for lang, label in (("ko", "차이 살펴보기"), ("en", "Observe")):
            with self.subTest(populated_lang=lang):
                page = start(lang=lang)
                self.assertIn(label, page.button(key="rvs_step_0").label)
                self.assertEqual(len(state(page)["investigations"]), 4)
                self.assertIn("<b>04</b>", html(page))
                self.assertEqual(sum(len(r["verifications"]) for r in state(page)["investigations"].values()), 0)
                self.assert_no_runs(page)

    def test_four_stories_five_steps_preserve_source_wording(self):
        page = start()
        for story in fixture()["stories"]:
            with self.subTest(story=story["id"]):
                page.button(key="rvs_story_" + story["id"]).click()
                clean(page)
                self.assertEqual(page.session_state["rvs_story_id"], story["id"])
                self.assertEqual(page.session_state["rvs_stage"], 0)
                for number in range(5):
                    stage(page, number)
                    self.assertEqual(page.session_state["rvs_stage"], number)
                    self.assertFalse(page.error)
                    if number == 1:
                        self.assertIn("ND (original wording)", html(page))
                        self.assertIn("<0.7 fixture-unit", html(page))
                        self.assertIn("Conforms (qualitative only)", html(page))
                    self.assertEqual(row(page, story["id"])["status"], "open")
                self.assert_no_runs(page)
        memo = studio.review_text(fixture(), state(page))
        self.assertIn("ND (original wording)", memo)
        self.assertIn("<0.7 fixture-unit", memo)
        self.assertIn("Conforms (qualitative only)", memo)
        self.assertEqual(page.session_state['_fixture_data']["observations"][0]["value"], None)

    def test_batch_reported_value_filters_preserve_blanks_and_dashes(self):
        data = fixture()
        data["observations"] = [
            {"batch": "Fixture batch A", "study": "DP accelerated", "metric": "AS", "timepoint": "Fixture interval A",
             "reported_text": "17.25", "qualifier": "numeric_reported", "source_id": "F01", "pdf_page": 3},
            {"batch": "Fixture batch A", "study": "DP long-term", "metric": "S", "timepoint": "Fixture interval B",
             "reported_text": "", "value": None, "qualifier": "not_reported", "source_id": "F02", "pdf_page": 4},
            {"batch": "Fixture batch B", "study": "DP long-term", "metric": "Total", "timepoint": "Fixture interval B",
             "reported_text": "-", "value": None, "qualifier": "dash_unspecified", "source_id": "F01", "pdf_page": 5},
        ]
        page = start(data)
        original_state = deepcopy(state(page))
        page.button(key="rvs_story_fixture_impurities").click()
        clean(page)
        self.assertIn("배치 확인값 살펴보기", [item.label for item in page.expander])
        self.assertEqual(page.selectbox(key="rvs_batch_fixture_impurities").value, "Fixture batch A")
        self.assertEqual(page.selectbox(key="rvs_study_fixture_impurities").value, "DP accelerated")
        table = page.dataframe[0].value
        self.assertEqual(list(table.columns), ["항목", "시점", "원문값", "표기 상태", "출처"])
        self.assertEqual(table["항목"].tolist(), ["AS"])
        self.assertEqual(table["원문값"].tolist(), ["17.25"])
        self.assertEqual(table["출처"].tolist(), ["F01 · p3"])
        page.selectbox(key="rvs_study_fixture_impurities").set_value("DP long-term")
        clean(page)
        table = page.dataframe[0].value
        self.assertEqual(table["항목"].tolist(), ["S"])
        self.assertEqual(table["원문값"].tolist(), [""])
        self.assertEqual(table["표기 상태"].tolist(), ["공란"])
        self.assertEqual(table["출처"].tolist(), ["F02 · p4"])
        page.selectbox(key="rvs_batch_fixture_impurities").set_value("Fixture batch B")
        clean(page)
        table = page.dataframe[0].value
        self.assertEqual(table["항목"].tolist(), ["Total"])
        self.assertEqual(table["원문값"].tolist(), ["-"])
        self.assertEqual(table["표기 상태"].tolist(), ["대시 · 의미 미정"])
        self.assertEqual(page.selectbox(key="rvs_study_fixture_impurities").value, "DP long-term")
        page.button(key="rvs_story_fixture_stability").click()
        clean(page)
        self.assertEqual(page.selectbox(key="rvs_study_fixture_stability").value, "DP long-term")
        self.assertEqual(page.dataframe[0].value["원문값"].tolist(), [""])
        page.button(key="rvs_story_fixture_impurities").click()
        clean(page)
        self.assertEqual(page.selectbox(key="rvs_batch_fixture_impurities").value, "Fixture batch B")
        self.assertEqual(page.selectbox(key="rvs_study_fixture_impurities").value, "DP long-term")
        self.assertEqual(page.dataframe[0].value["원문값"].tolist(), ["-"])
        stage(page, 1)
        stage(page, 0)
        self.assertEqual(page.selectbox(key="rvs_batch_fixture_impurities").value, "Fixture batch B")
        self.assertEqual(page.selectbox(key="rvs_study_fixture_impurities").value, "DP long-term")
        page.button(key="rvs_story_fixture_stability").click()
        clean(page)
        # Navigation is now durable presentation state; filtering must still
        # leave every investigation and the other envelope fields unchanged.
        self.assertEqual({k: v for k, v in state(page).items() if k != "navigation"},
                         {k: v for k, v in original_state.items() if k != "navigation"})
        self.assertEqual(state(page)["navigation"]["story_id"], "fixture_stability")
        self.assertTrue(all(record["status"] == "open" and not record["verifications"] for record in state(page)["investigations"].values()))
        self.assertEqual(page.session_state['_fixture_data']["observations"], data["observations"])
        self.assertEqual(page.session_state['_fixture_data']["calculations"], [])
        self.assert_no_runs(page)

    def test_inconclusive_impact_and_provisional_choice_are_separate(self):
        page = start()
        verify(page)
        saved = row(page)
        hid = next(iter(saved["hypotheses"]))
        self.assertEqual(investigations.hypothesis_assessment(saved, hid), "inconclusive")
        self.assertEqual(saved["hypotheses"][hid]["cause_status"], "candidate")
        self.assertIn("미결", captions(page))
        self.assertEqual(len(saved["verifications"]), 1)
        self.assertIn("revision Z", saved["verifications"][0]["evidence"])
        self.assertIsNone(saved["impact"])
        impact(page)
        page.text_input(key="rvs_value_fixture_formulation").set_value("Fixture wording B / review scope only")
        page.text_area(key="rvs_value_reason_fixture_formulation").set_value("Temporary comparison basis; execution is unverified.")
        page.text_input(key="rvs_value_reviewer_fixture_formulation").set_value("Fixture reviewer")
        submit(page, "rvs_value_form_fixture_formulation")
        saved = row(page)
        self.assertEqual(saved["status"], "open")
        self.assertIsNone(saved["closure"])
        self.assertTrue(saved["value_choice"]["provisional"])
        self.assertEqual(saved["impact"]["scope"], "Synthetic document scope only")
        self.assertEqual(investigations.hypothesis_assessment(saved, hid), "inconclusive")
        self.assert_no_runs(page)

    def test_unverified_closure_and_empty_verification_are_rejected(self):
        page = start()
        stage(page, 2)
        submit(page, "rvs_verify_form_fixture_formulation")
        self.assertTrue(page.error)
        self.assertEqual(row(page)["verifications"], [])
        impact(page)
        stage(page, 4)
        page.text_area(key="rvs_close_reason_fixture_formulation").set_value("Fixture intended closure without verification")
        page.text_input(key="rvs_close_reviewer_fixture_formulation").set_value("Fixture reviewer")
        submit(page, "rvs_close_form_fixture_formulation")
        self.assertTrue(page.error)
        self.assertEqual(row(page)["status"], "open")
        self.assertIsNone(row(page)["closure"])
        self.assertEqual(len(page.get("download_button")), 2)
        self.assert_no_runs(page)

    def test_evidence_direction_and_story_records_remain_independent(self):
        page = start()
        verify(page, "supports")
        first_hid = next(iter(row(page)["hypotheses"]))
        self.assertEqual(investigations.hypothesis_assessment(row(page), first_hid), "supported")
        self.assertIn("지지 근거 기록", captions(page))
        self.assertEqual(row(page)["status"], "open")
        page.button(key="rvs_story_fixture_impurities").click()
        clean(page)
        verify(page, "refutes", sid="fixture_impurities")
        second = row(page, "fixture_impurities")
        second_hid = next(iter(second["hypotheses"]))
        self.assertEqual(investigations.hypothesis_assessment(second, second_hid), "refuted")
        self.assertIn("반박 근거 기록", captions(page))
        self.assertEqual(len(row(page)["verifications"]), 1)
        self.assertEqual(len(second["verifications"]), 1)
        self.assertNotEqual(first_hid, second_hid)
        page.button(key="rvs_story_fixture_formulation").click()
        clean(page)
        verify(page, "refutes")
        self.assertEqual(investigations.hypothesis_assessment(row(page), first_hid), "mixed")
        self.assertIn("지지·반박 근거 공존", captions(page))
        self.assertTrue(all(h["cause_status"] == "candidate" for h in row(page)["hypotheses"].values()))
        self.assertEqual(sum(len(r["verifications"]) for r in state(page)["investigations"].values()), 3)
        self.assertEqual(sum(r["status"] == "closed" for r in state(page)["investigations"].values()), 0)
        self.assert_no_runs(page)

    def test_explicit_limited_closure_requires_use_restrictions(self):
        page = start()
        verify(page)
        impact(page)
        stage(page, 4)
        page.selectbox(key="rvs_close_kind_fixture_formulation").set_value("limited")
        page.text_area(key="rvs_close_reason_fixture_formulation").set_value("Fixture evidence remains unavailable")
        page.text_input(key="rvs_close_reviewer_fixture_formulation").set_value("Fixture reviewer")
        submit(page, "rvs_close_form_fixture_formulation")
        self.assertTrue(page.error)
        self.assertEqual(row(page)["status"], "open")
        page.text_area(key="rvs_close_limits_fixture_formulation").set_value("Do not apply the synthetic choice to any batch disposition.")
        submit(page, "rvs_close_form_fixture_formulation")
        self.assertFalse(page.error)
        self.assertEqual(row(page)["status"], "closed")
        self.assertEqual(row(page)["closure"]["disposition"], "limited")
        self.assertIn("Do not apply", row(page)["closure"]["limitations"])
        self.assertEqual(sum(r["status"] == "closed" for r in state(page)["investigations"].values()), 1)
        self.assertIn("한계부 종결", html(page))
        closed = deepcopy(row(page))
        # Reopening needs an explicit reason and preserves the limited closure.
        submit(page, "rvs_reopen_form_fixture_formulation")
        self.assertTrue(page.error)
        self.assertEqual(row(page), closed)
        page.text_area(key="rvs_reopen_reason_fixture_formulation").set_value("New synthetic evidence requires review")
        page.text_input(key="rvs_reopen_reviewer_fixture_formulation").set_value("Fixture reviewer")
        submit(page, "rvs_reopen_form_fixture_formulation")
        reopened = row(page)
        self.assertFalse(page.error)
        self.assertEqual(reopened["status"], "open")
        self.assertIsNone(reopened["closure"])
        self.assertEqual(reopened["closure_history"][-1], closed["closure"])
        self.assertEqual(reopened["verifications"], closed["verifications"])
        self.assertEqual(reopened["impact"], closed["impact"])
        self.assertTrue(any(event["event"] == "investigation_reopened" for event in reopened["history"]))
        self.assertTrue(any(event["event"] == "reopen_review_recorded" for event in reopened["history"]))
        self.assert_no_runs(page)

    def test_topic_stage_memory_and_navigation_export(self):
        page = start()
        investigations_before = deepcopy(state(page)["investigations"])
        stage(page, 3)
        page.button(key="rvs_story_fixture_impurities").click()
        clean(page)
        self.assertEqual(page.session_state["rvs_stage"], 0)
        stage(page, 2)
        page.button(key="rvs_story_fixture_formulation").click()
        clean(page)
        self.assertEqual(page.session_state["rvs_stage"], 3)
        page.button(key="rvs_story_fixture_impurities").click()
        clean(page)
        self.assertEqual(page.session_state["rvs_stage"], 2)
        navigation = state(page)["navigation"]
        self.assertEqual(navigation["stages"]["fixture_formulation"], 3)
        self.assertEqual(navigation["stages"]["fixture_impurities"], 2)
        loaded = studio.import_session(json.dumps(state(page)).encode(), fixture())
        self.assertEqual(loaded["navigation"], navigation)
        self.assertEqual(state(page)["investigations"], investigations_before)
        self.assert_no_runs(page)

    def test_overview_resume_and_next_check_use_saved_records(self):
        page = start()
        stage(page, 1)
        investigations_before = deepcopy(state(page)["investigations"])
        page.button(key="rvs_overview_button").click()
        clean(page)
        self.assertTrue(page.session_state["rvs_overview_open"])
        self.assertEqual(len(page.get("progress")), 0)
        self.assertIn("현재 검증 0건", html(page))
        page.button(key="rvs_resume_fixture_formulation").click()
        clean(page)
        self.assertFalse(page.session_state["rvs_overview_open"])
        self.assertEqual(page.session_state["rvs_stage"], 1)
        self.assertEqual(state(page)["investigations"], investigations_before)
        page.button(key="rvs_overview_button").click()
        clean(page)
        page.button(key="rvs_action_fixture_impurities").click()
        clean(page)
        self.assertEqual(page.session_state["rvs_story_id"], "fixture_impurities")
        self.assertEqual(page.session_state["rvs_stage"], 2)
        self.assertEqual(state(page)["investigations"], investigations_before)
        verify(page, sid="fixture_impurities")
        after_verification = deepcopy(state(page)["investigations"])
        page.button(key="rvs_overview_button").click()
        clean(page)
        self.assertIn("영향평가 필요", html(page))
        self.assertIn("현재 검증 1건", html(page))
        page.button(key="rvs_action_fixture_impurities").click()
        clean(page)
        self.assertEqual(page.session_state["rvs_stage"], 3)
        self.assertEqual(state(page)["investigations"], after_verification)
        self.assertIsNone(row(page, "fixture_impurities")["impact"])
        self.assert_no_runs(page)

    def test_custom_hypothesis_stays_candidate_and_displays_own_evidence(self):
        page = start()
        verify(page)
        impact(page)
        stage(page, 2)
        title = "Fixture alternative calibration path"
        mechanism = "A separate fixture reference assignment could apply."
        expected = "Unique synthetic reference certificate and assignment worksheet"
        page.text_input(key="rvs_new_hyp_title_fixture_formulation").set_value(title)
        page.text_area(key="rvs_new_hyp_mechanism_fixture_formulation").set_value(mechanism)
        page.text_area(key="rvs_new_hyp_expected_fixture_formulation").set_value(expected)
        submit(page, "rvs_add_hyp_form_fixture_formulation")
        saved = row(page)
        self.assertEqual(len(saved["hypotheses"]), 4)
        hid = next(hid for hid, item in saved["hypotheses"].items() if item["title"] == title)
        self.assertEqual(saved["hypotheses"][hid]["cause_status"], "candidate")
        self.assertEqual(saved["hypotheses"][hid]["expected_evidence"], expected)
        self.assertEqual(investigations.hypothesis_assessment(saved, hid), "untested")
        self.assertEqual(len(saved["verifications"]), 1)
        self.assertTrue(saved["impact"]["stale"])
        self.assertEqual(saved["status"], "open")
        page.radio(key="rvs_hyp_fixture_formulation").set_value(hid)
        clean(page)
        self.assertEqual(card_body(page, "가설을 구분할 근거"), expected)
        loaded = studio.import_session(json.dumps(state(page)).encode(), fixture())
        self.assertEqual(loaded["investigations"]["fixture_formulation"]["hypotheses"][hid], saved["hypotheses"][hid])
        self.assert_no_runs(page)

    def test_each_candidate_displays_own_evidence_without_positional_check_mapping(self):
        data = fixture()
        # These are topic-level questions, deliberately in a different order
        # and count from the hypothesis list; they are not candidate links.
        data["stories"][0]["checks"] = [
            {"question": "Fixture unrelated rounding question", "evidence": "Fixture rounding worksheet", "discriminates": "Topic-wide question only"},
            {"question": "Fixture unrelated reporting question", "evidence": "Fixture report-generation record", "discriminates": "Topic-wide question only"},
        ]
        page = start(data)
        original = deepcopy(state(page)["investigations"])
        stage(page, 2)
        for hid, hypothesis in row(page)["hypotheses"].items():
            with self.subTest(candidate=hypothesis["title"]):
                page.radio(key="rvs_hyp_fixture_formulation").set_value(hid)
                clean(page)
                self.assertEqual(card_body(page, "가설을 구분할 근거"), hypothesis["expected_evidence"])
                self.assertEqual(investigations.hypothesis_assessment(row(page), hid), "untested")
                self.assertEqual(row(page)["hypotheses"][hid]["cause_status"], "candidate")
        self.assertIn("이 주제의 확인 질문", [item.label for item in page.expander])
        for check in data["stories"][0]["checks"]:
            self.assertIn(check["question"], html(page))
            self.assertIn(check["evidence"], html(page))
        self.assertEqual(state(page)["investigations"], original)
        self.assert_no_runs(page)

    def test_animation_preference_survives_hidden_widget_and_replay(self):
        page = start()
        investigations_before = deepcopy(state(page)["investigations"])
        page.toggle(key="rvs_presentation").set_value(False)
        clean(page)
        page.toggle(key="rvs_animate").set_value(False)
        clean(page)
        self.assertFalse(page.session_state["rvs_preferences"]["animate"])
        page.toggle(key="rvs_presentation").set_value(True)
        clean(page)
        self.assertFalse(any(item.key == "rvs_animate" for item in page.toggle))
        stage(page, 1)
        replay_before = deepcopy(state(page))
        page.button(key="rvs_replay_button").click()
        clean(page)
        self.assertEqual(state(page), replay_before)
        self.assertFalse(page.session_state["rvs_preferences"]["animate"])
        page.toggle(key="rvs_presentation").set_value(False)
        clean(page)
        self.assertFalse(page.toggle(key="rvs_animate").value)
        page.button(key="rvs_overview_button").click()
        clean(page)
        page.button(key="rvs_overview_back").click()
        clean(page)
        self.assertFalse(page.toggle(key="rvs_presentation").value)
        self.assertFalse(page.toggle(key="rvs_animate").value)
        self.assertEqual(state(page)["investigations"], investigations_before)
        self.assert_no_runs(page)

    def test_hypothesis_selection_survives_stage_and_topic_cleanup(self):
        page = start()
        investigations_before = deepcopy(state(page)["investigations"])
        stage(page, 2)
        selected = list(row(page)["hypotheses"])[1]
        page.radio(key="rvs_hyp_fixture_formulation").set_value(selected)
        clean(page)
        stage(page, 1)
        stage(page, 2)
        self.assertEqual(page.radio(key="rvs_hyp_fixture_formulation").value, selected)
        page.button(key="rvs_story_fixture_impurities").click()
        clean(page)
        stage(page, 2)
        other_selected = list(row(page, "fixture_impurities")["hypotheses"])[2]
        page.radio(key="rvs_hyp_fixture_impurities").set_value(other_selected)
        clean(page)
        page.button(key="rvs_story_fixture_formulation").click()
        clean(page)
        self.assertEqual(page.session_state["rvs_stage"], 2)
        self.assertEqual(page.radio(key="rvs_hyp_fixture_formulation").value, selected)
        page.button(key="rvs_story_fixture_impurities").click()
        clean(page)
        self.assertEqual(page.radio(key="rvs_hyp_fixture_impurities").value, other_selected)
        self.assertEqual(state(page)["investigations"], investigations_before)
        self.assert_no_runs(page)

    def test_memo_scope_preference_survives_stage_and_topic_cleanup(self):
        page = start()
        investigations_before = deepcopy(state(page)["investigations"])
        stage(page, 4)
        page.radio(key="rvs_report_scope").set_value("current")
        clean(page)
        self.assertEqual(page.session_state["rvs_preferences"]["memo_scope"], "current")
        preview = "\n".join(item.value for item in page.text)
        self.assertIn("Fixture formulation", preview)
        self.assertNotIn("Fixture impurities", preview)
        stage(page, 2)
        stage(page, 4)
        self.assertEqual(page.radio(key="rvs_report_scope").value, "current")
        page.button(key="rvs_story_fixture_impurities").click()
        clean(page)
        stage(page, 4)
        self.assertEqual(page.radio(key="rvs_report_scope").value, "current")
        preview = "\n".join(item.value for item in page.text)
        self.assertIn("Fixture impurities", preview)
        self.assertNotIn("Fixture formulation", preview)
        page.radio(key="rvs_report_scope").set_value("all")
        clean(page)
        preview = "\n".join(item.value for item in page.text)
        for story in fixture()["stories"]:
            self.assertIn(story["title"], preview)
        self.assertEqual(state(page)["investigations"], investigations_before)
        self.assert_no_runs(page)

    def test_removed_topic_is_archived_exportable_and_restored_as_stale(self):
        page = start()
        verify(page)
        original = deepcopy(row(page))
        reduced = fixture()
        reduced["stories"] = reduced["stories"][1:]
        reduced["case_fingerprint"] = "fixture-case-version-reduced"
        page.session_state['_fixture_data'] = reduced
        clean(page)
        saved = state(page)
        self.assertNotIn("fixture_formulation", saved["investigations"])
        self.assertEqual(saved["archived_investigations"]["fixture_formulation"], original)
        self.assertNotIn("fixture_formulation", saved["navigation"]["stages"])
        self.assertIn(saved["navigation"]["story_id"], saved["investigations"])
        imported = studio.import_session(json.dumps(saved).encode(), reduced)
        self.assertEqual(imported, saved)
        self.assertEqual(len(imported["investigations"]), 3)
        bad_archive = deepcopy(imported)
        bad_archive["archived_investigations"]["fixture_formulation"]["issue_id"] = "wrong-fixture-id"
        with self.assertRaises(ValueError):
            studio.import_session(json.dumps(bad_archive).encode(), reduced)
        bad_archive = deepcopy(imported)
        bad_archive["archived_investigations"]["fixture_impurities"] = deepcopy(imported["investigations"]["fixture_impurities"])
        with self.assertRaises(ValueError):
            studio.import_session(json.dumps(bad_archive).encode(), reduced)
        restored = fixture()
        restored["case_fingerprint"] = "fixture-case-version-restored"
        page.session_state['_fixture_data'] = restored
        clean(page)
        current = row(page)
        self.assertNotIn("fixture_formulation", state(page)["archived_investigations"])
        self.assertEqual(current["id"], original["id"])
        self.assertEqual(current["verifications"][0]["id"], original["verifications"][0]["id"])
        self.assertEqual(current["verifications"][0]["evidence"], original["verifications"][0]["evidence"])
        self.assertTrue(current["verifications"][0]["stale"])
        self.assertEqual(current["status"], "open")
        self.assertEqual(studio.import_session(json.dumps(state(page)).encode(), restored), state(page))
        self.assert_no_runs(page)

    def test_import_rejects_invalid_saved_navigation(self):
        page = start()
        stage(page, 3)
        original = deepcopy(state(page))
        self.assertEqual(studio.import_session(json.dumps(original).encode(), fixture()), original)
        for navigation in (
            [],
            {"story_id": "foreign-topic", "stages": {}},
            {"story_id": "fixture_formulation", "stages": []},
            {"story_id": "fixture_formulation", "stages": {"foreign-topic": 1}},
            {"story_id": "fixture_formulation", "stages": {"fixture_formulation": 5}},
            {"story_id": "fixture_formulation", "stages": {"fixture_formulation": -1}},
            {"story_id": "fixture_formulation", "stages": {"fixture_formulation": True}},
            {"story_id": "fixture_formulation", "stages": {"fixture_formulation": "2"}},
        ):
            with self.subTest(navigation=navigation):
                invalid = deepcopy(original)
                invalid["navigation"] = navigation
                with self.assertRaises(ValueError):
                    studio.import_session(json.dumps(invalid).encode(), fixture())
        self.assertEqual(state(page), original)
        self.assert_no_runs(page)

    def test_session_roundtrip_rejects_wrong_case_scope_and_identity(self):
        page = start()
        verify(page)
        payload = json.dumps(state(page), ensure_ascii=False).encode("utf-8")
        imported = studio.import_session(payload, fixture())
        self.assertEqual(imported, state(page))
        imported["case_name"] = "Independent imported copy"
        self.assertNotEqual(imported, state(page))
        for mutation in ("fingerprint", "case_name", "scope", "identity", "invalid_state"):
            with self.subTest(mutation=mutation):
                invalid = deepcopy(state(page))
                if mutation == "fingerprint":
                    invalid["case_fingerprint"] = "another-fixture-version"
                elif mutation == "case_name":
                    invalid["case_name"] = "Another synthetic case"
                elif mutation == "scope":
                    invalid["investigations"].pop("fixture_stability")
                elif mutation == "identity":
                    invalid["investigations"]["fixture_formulation"]["issue_id"] = "foreign-fixture-issue"
                else:
                    invalid["investigations"]["fixture_formulation"]["status"] = "closed"
                with self.assertRaises(ValueError):
                    studio.import_session(json.dumps(invalid).encode(), fixture())
        self.assertEqual(row(page)["status"], "open")
        self.assert_no_runs(page)

    def test_changed_source_packet_invalidates_prior_review(self):
        page = start()
        verify(page)
        impact(page)
        snapshot = deepcopy(row(page))
        changed = fixture()
        changed["case_fingerprint"] = "fixture-case-version-b"
        changed["stories"][0]["facts"][0]["value"] = "Revised synthetic source wording"
        page.session_state['_fixture_data'] = changed
        clean(page)
        current = row(page)
        self.assertEqual(snapshot["verifications"][0]["stale"], False)
        self.assertTrue(current["verifications"][0]["stale"])
        self.assertTrue(current["impact"]["stale"])
        hid = next(iter(current["hypotheses"]))
        self.assertEqual(investigations.hypothesis_assessment(current, hid), "untested")
        self.assertEqual(current["status"], "open")
        self.assert_no_runs(page)

    def test_nullable_source_snapshot_fields_and_invalid_source_record(self):
        data = fixture()
        data["sources"].append({"id": "F03", "title": None})
        data["stories"][0]["facts"].append({"label": "Unlinked synthetic snapshot", "value": None, "source_id": None, "location": None})
        # Exercise the actual loader boundary, rather than fabricating its output.
        with tempfile.TemporaryDirectory(prefix="vcc-studio-fixture-") as folder:
            path = Path(folder) / "fixture.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            normalized = case_data.load_case(path)
            self.assertEqual(normalized["stories"][0]["facts"][-1]["value"], "")
            self.assertEqual(normalized["stories"][0]["facts"][-1]["source_id"], "")
            page = start(normalized)
            stage(page, 1)
            self.assertIn("Unlinked synthetic snapshot", html(page))
            self.assertFalse(page.error)
            self.assert_no_runs(page)
            data["sources"].append(None)
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(case_data.CaseDataError):
                case_data.load_case(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
