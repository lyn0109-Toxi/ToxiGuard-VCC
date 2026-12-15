"""Synthetic document-summary UI regressions; no business source material."""
import copy
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from document_insights import analyse_units
from document_insights_ui import INSIGHTS_STYLE
from document_intake import add_file, new_intake
from streamlit.testing.v1 import AppTest

ROOT = str(Path(__file__).resolve().parents[1])
UNITS = [
    {"location": "Page 1", "source_ref": {"page": 1}, "text":
     "Product name: Synthetic candidate\n3.2.S.4.1 Specification\n"
     "Assay acceptance criteria 98-102%. RAW_SOURCE_ONLY_SPEC"},
    {"location": "Page 2", "source_ref": {"page": 2}, "text":
     "3.2.P.8 Stability\nStorage time points: ND; dash -; not submitted. RAW_SOURCE_ONLY_STABILITY"},
    {"location": "Page 3", "source_ref": {"page": 3}, "text":
     "Manufacturing process control. RAW_SOURCE_ONLY_MANUFACTURE"},
]
RAW_PARENT = {"근거 원문·출처 상세", "Source evidence and provenance"}


def walk(node, ancestors=()):
    """Retain actual Streamlit expander ancestry, including nested forms."""
    yield node, ancestors
    for child in getattr(node, "children", {}).values():
        yield from walk(child, ancestors + (node,))


def under_raw(ancestors):
    return any(getattr(item, "type", None) == "expander"
               and item.label in RAW_PARENT and not item.proto.expanded
               for item in ancestors)


def visible_html(page):
    return "\n".join(node.proto.body for node, parents in walk(page._tree)
                     if getattr(node, "type", None) == "html" and not under_raw(parents))


def fixture(result=None, standalone=False, lang="ko"):
    result = result if result is not None else analyse_units(copy.deepcopy(UNITS))
    state = add_file(new_intake(), "synthetic-summary.txt", b"Synthetic summary fixture", ["CTD.3.2.S.4"])
    file_id = next(iter(state["files"]))
    script = f'''
import sys
import streamlit as st
sys.path.insert(0, {ROOT!r})
from document_insights_ui import render_insight_result
st.session_state.setdefault("fixture_result", {result!r})
st.session_state.setdefault("fixture_intake", {state!r})
st.session_state.setdefault("profile_values", {{"product": "SYNTHETIC", "batch": "B-0"}})
st.session_state.setdefault("evidence_df", [{{"sentinel": "unchanged"}}])
render_insight_result({file_id!r}, "synthetic-summary.txt", st.session_state.fixture_result, {lang!r},
                      intake_state={"None" if standalone else "st.session_state.fixture_intake"})
'''
    page = AppTest.from_string(script, default_timeout=20).run()
    return page, file_id


class Tags(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.items = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.items.append((tag, dict(attrs)))


class DocumentSummaryTests(unittest.TestCase):
    def assert_healthy(self, page):
        self.assertFalse(page.exception, [item.message for item in page.exception])

    def assert_raw_closed(self, page):
        codes = [(item, parents) for item, parents in walk(page._tree)
                 if getattr(item, "type", None) == "code"]
        self.assertTrue(codes, "Raw source must remain available for explicit inspection")
        self.assertTrue(all(under_raw(parents) for _, parents in codes))
        parents = [item for item in page.expander if item.label in RAW_PARENT]
        self.assertGreaterEqual(len(parents), 1)
        self.assertTrue(all(not parent.proto.expanded for parent in parents))

    def test_default_has_summary_visual_and_literal_identity_without_open_raw(self):
        page, _ = fixture()
        self.assert_healthy(page)
        self.assert_raw_closed(page)
        html = visible_html(page)
        self.assertIn('class="vcc-insight-topic-summary"', html)
        self.assertIn('class="vcc-insight-topic-flow"', html)
        self.assertIn("Synthetic candidate", html)
        self.assertIn("추출 기반 자동 요약", html)
        self.assertNotIn("RAW_SOURCE_ONLY", html)
        captions = " ".join(item.value for item in page.caption)
        self.assertIn("키워드가 일치한 원문 블록", captions)
        self.assertIn("제출 완전성이나 위험 점수가 아닙니다", captions)

    def test_topic_change_keeps_matching_section_and_does_not_create_review(self):
        page, _ = fixture()
        before = copy.deepcopy(page.session_state["fixture_result"])
        page.radio(key="doc_insights_topic").set_value("stability").run()
        self.assert_healthy(page)
        html = visible_html(page)
        self.assertIn("안정성·사용기간", html)
        self.assertIn("3.2.P.8", html)
        self.assertNotIn("3.2.S.4.1", html)
        self.assertNotIn("RAW_SOURCE_ONLY", html)
        self.assertEqual(page.session_state["fixture_result"], before)
        self.assertEqual(page.session_state["customer_document_trace"]["evidence"], [])
        self.assertEqual(page.session_state["profile_values"], {"product": "SYNTHETIC", "batch": "B-0"})
        self.assertEqual(page.session_state["evidence_df"], [{"sentinel": "unchanged"}])
        self.assert_raw_closed(page)

    def test_no_unrelated_section_is_invented_for_topic(self):
        page, _ = fixture()
        page.radio(key="doc_insights_topic").set_value("manufacture").run()
        self.assert_healthy(page)
        html = visible_html(page)
        self.assertIn("직접 연결된 섹션 표기 없음", html)
        self.assertNotIn("3.2.S.4.1", html)
        self.assertNotIn("3.2.P.8", html)

    def test_evidence_capture_is_inside_details_and_preserves_source(self):
        page, file_id = fixture()
        page.radio(key="doc_insights_topic").set_value("stability").run()
        nodes = [(item, parents) for item, parents in walk(page._tree)
                 if getattr(item, "key", None) == "trace_capture_location"]
        self.assertEqual(len(nodes), 1)
        self.assertTrue(under_raw(nodes[0][1]))
        next(item for item in page.text_input if item.label == "검토한 값·해석").set_value("Synthetic checked value; ND remains qualitative")
        next(item for item in page.text_input if item.label == "검토자").set_value("Synthetic reviewer")
        next(item for item in page.button if item.label == "출처 연결 검토 기록 저장").click().run()
        self.assert_healthy(page)
        records = page.session_state["customer_document_trace"]["evidence"]
        self.assertEqual(len(records), 1)
        record = records[0]
        topic = next(item for item in page.session_state["fixture_result"]["topics"] if item["key"] == "stability")
        self.assertEqual(record["file_id"], file_id)
        self.assertEqual(record["topic"], "stability")
        self.assertEqual(record["location"], topic["evidence"][0]["location"])
        self.assertEqual(record["source_ref"], topic["evidence"][0]["source_ref"])
        self.assertEqual(record["excerpt"], topic["evidence"][0]["excerpt"])
        self.assertIn("ND; dash -; not submitted", record["excerpt"])
        self.assertEqual(record["status"], "unconfirmed")
        self.assertEqual(record["reviewer"], "Synthetic reviewer")
        self.assert_raw_closed(page)

    def test_standalone_downloads_remain_and_raw_is_closed(self):
        page, _ = fixture(standalone=True, lang="en")
        self.assert_healthy(page)
        self.assert_raw_closed(page)
        labels = [item.label for item in page.get("download_button")]
        self.assertIn("Download extracted text (TXT)", labels)
        self.assertIn("Download extracted results (JSON)", labels)
        self.assertFalse(any(getattr(item, "key", None) == "trace_capture_location"
                             for item, _ in walk(page._tree)))
        self.assertIn("Generated extraction summary", visible_html(page))

    def test_unmatched_text_remains_unassessed_with_raw_available(self):
        result = analyse_units([{"location": "Line 1", "text": "Uncategorised source. ND - not submitted."}])
        page, _ = fixture(result, standalone=True)
        self.assert_healthy(page)
        self.assertFalse([widget for widget in page.radio if widget.key == "doc_extraction_topic"])
        self.assertTrue(any(widget.key.endswith("_domain") for widget in page.radio))
        self.assert_raw_closed(page)
        self.assertTrue(any("일치한 주제가 없습니다" in item.value for item in page.info))
        self.assertTrue(any("ND - not submitted" in item.value for item in page.code))
        self.assertNotIn("ND - not submitted", visible_html(page))

    def test_untrusted_display_fields_cannot_insert_html_or_markdown_images(self):
        result = analyse_units(copy.deepcopy(UNITS))
        attack = '<script>bad()</script><img src="https://example.invalid/x" onerror="bad()"> ![pixel](https://example.invalid/p)'
        result["drugs"][0]["name"] = attack
        topic = next(item for item in result["topics"] if item["key"] == "specification")
        topic["ko"] = attack
        topic["review_ko"] = attack
        page, _ = fixture(result)
        page.radio(key="doc_insights_topic").set_value("specification").run()
        self.assert_healthy(page)
        html = visible_html(page)
        self.assertIn("&lt;script&gt;", html)
        for tag, attrs in Tags(html).items:
            self.assertNotIn(tag, {"script", "iframe"})
            self.assertFalse(any(key.startswith("on") for key in attrs))
            if tag == "img":
                self.assertTrue(attrs.get("src", "").startswith("data:image/"))
        self.assertTrue(any(r"\!\[pixel\]" in option for option in page.radio(key="doc_insights_topic").options))
        self.assert_raw_closed(page)

    def test_finite_motion_and_reduced_motion_fallback_are_present(self):
        self.assertIn("prefers-reduced-motion:reduce", INSIGHTS_STYLE)
        self.assertIn("animation:none!important", INSIGHTS_STYLE)
        self.assertNotIn("infinite", INSIGHTS_STYLE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
