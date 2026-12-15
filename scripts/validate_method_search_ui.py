"""Full-app regressions for immediate, scoped method-search comparisons.

Only the remote lookup boundary is stubbed. The real search form, catalog,
comparison, source widgets, workspace changes and navigation run unchanged.
All fixture product identities and user edits below are synthetic.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from html import unescape
from pathlib import Path
import re
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analytical_workspace import new_workspace, select_tests
from fda_reference_catalog import Localized, STARTER_CATALOG

STATE_KEY = "analytical_method_workspace"
PREFIX = "reference_review_lookup"
API = "us-acetaminophen-api-usp"
TABLET = "us-acetaminophen-tablets-usp"
TELMI = "kr-telmisartan-api"
TELMI_TABLET = "us-telmisartan-tablets-usp"
COMBINATION = "us-telmisartan-amlodipine-tablets-usp"
AMLODIPINE_API = "us-amlodipine-besylate-api-usp"
AMLODIPINE_TABLET = "us-amlodipine-besylate-tablets-usp"


def run(page: AppTest) -> AppTest:
    page.run(timeout=30)
    if page.exception:
        raise AssertionError([(error.message, error.stack_trace) for error in page.exception])
    return page


def workspace() -> dict:
    result = new_workspace()
    result["product"].update({"material_type": "api", "name": "Synthetic previous subject", "api_name": "Synthetic previous subject", "market": "KR"})
    select_tests(result, ["assay"])
    result["tests"]["assay"].update({"specification": "Synthetic existing criterion", "procedure": "Synthetic existing method"})
    return result


def start(query: str = "", *, lang: str = "ko", imported=(), page_key: str = "reference_review") -> AppTest:
    source = (
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "import app\nimport streamlit as st\nimport fda_reference_ui\n"
        "from validation_extension import apply_validation_extension\n"
        "from analytical_workspace_ui import apply_analytical_workspace\n"
        "from evidence_workbench_ui import apply_evidence_workbench\n"
        "# Stub only the external service boundary for deterministic offline tests.\n"
        "fda_reference_ui._fetch_public_lookup = lambda *args, **kwargs: fda_reference_ui._PublicLookup((), (), False)\n"
        "apply_validation_extension(app)\napply_analytical_workspace(app)\napply_evidence_workbench(app)\n"
        "app.main()\n"
        "def restore_invalid_fixture_state():\n"
        f"    widgets = st.session_state.get({PREFIX!r}, {{}}).get('widget_keys', {{}})\n"
        "    for suffix in ('api', 'source', 'test'):\n"
        "        if suffix in widgets:\n"
        "            st.session_state[widgets[suffix]] = 'synthetic-invalid-restored-value'\n"
        "st.button('Restore invalid fixture state', key='_fixture_invalid_restore', on_click=restore_invalid_fixture_state)\n"
    )
    page = AppTest.from_string(source, default_timeout=30)
    page.query_params.update({"enter": "1", "page": page_key, "lang": lang})
    page.session_state[STATE_KEY] = workspace()
    page.session_state[("reference" if page_key == "reference" else "reference_review") + "_query"] = query
    page.session_state["reference_imported"] = tuple(imported)
    return run(page)


def search(page: AppTest, query: str) -> AppTest:
    page.text_input(key="reference_review_query_input").set_value(query)
    page.button(key="reference_review_search").click()
    return run(page)


def summary(page: AppTest) -> dict:
    return page.session_state[PREFIX]


def widget_key(page: AppTest, suffix: str) -> str:
    return summary(page)["widget_keys"][suffix]


def html(page: AppTest) -> str:
    return "\n".join(element.proto.body for element in page.get("html"))


def graphic(page: AppTest, kind: str) -> str:
    marker = '<section class="msv-' + kind + '"'
    found = [element.proto.body for element in page.get("html") if marker in element.proto.body]
    if len(found) != 1:
        raise AssertionError(f"Expected one primary {kind} graphic, found {len(found)}")
    return found[0]


def visible(page: AppTest) -> str:
    parts = [unescape(re.sub(r"<[^>]*>", " ", html(page)))]
    for name in ("markdown", "caption", "info", "warning", "text"):
        parts.extend(str(element.value) for element in getattr(page, name, []))
    return "\n".join(parts)


class MethodSearchUI(unittest.TestCase):
    def test_besylate_api_can_be_compared_with_combination_without_changing_the_workspace(self):
        page = start("트윈스타 40/5")
        before = deepcopy(page.session_state[STATE_KEY])
        self.assertIn(AMLODIPINE_API, summary(page)["linked_reference_ids"])
        self.assertNotIn(AMLODIPINE_TABLET, summary(page)["linked_reference_ids"])
        page.selectbox(key=widget_key(page, "api")).set_value(AMLODIPINE_API)
        run(page)
        matrix = graphic(page, "matrix")
        self.assertIn('data-reference="' + AMLODIPINE_API + '"', matrix)
        self.assertIn('data-reference="' + COMBINATION + '"', matrix)
        self.assertIn("97.0–102.0", matrix)
        self.assertIn("90.0–110.0", matrix)
        self.assertIn("무수물", matrix)
        self.assertIn("유리염기", matrix)
        self.assertEqual(page.session_state[STATE_KEY], before)

    def test_norvasc_search_uses_separate_api_and_single_tablet_references(self):
        page = start("노바스크정5mg")
        self.assertEqual(summary(page)["linked_reference_ids"], [AMLODIPINE_API, AMLODIPINE_TABLET])
        self.assertNotIn(COMBINATION, summary(page)["linked_reference_ids"])
        matrix = graphic(page, "matrix")
        self.assertIn("97.0–102.0", matrix)
        self.assertIn("90.0–110.0", matrix)
        self.assertIn("유리염기", matrix)
        self.assertEqual(page.session_state[STATE_KEY], workspace())
        search(page, "S-Amlodipine")
        self.assertFalse(summary(page)["linked_reference_ids"])
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_real_search_form_connects_brand_to_api_and_tablet_criteria_without_editing_workspace(self):
        page = start()
        before = deepcopy(page.session_state[STATE_KEY])
        search(page, "타이레놀")
        self.assertEqual(page.session_state["active_page"], "reference_review")
        self.assertEqual(page.text_input(key="reference_review_query_input").value, "타이레놀")
        info = summary(page)
        self.assertEqual(info["query"], "타이레놀")
        self.assertIn(API, info["linked_reference_ids"])
        self.assertIn(TABLET, info["linked_reference_ids"])
        self.assertIn(API, info["selected_reference_ids"])
        self.assertIn(TABLET, info["selected_reference_ids"])
        self.assertNotIn("kr-tylenol-500-202106092", info["selected_reference_ids"])
        matrix = graphic(page, "matrix")
        self.assertIn('data-reference="' + API + '"', matrix)
        self.assertIn('data-reference="' + TABLET + '"', matrix)
        self.assertIn("98.0–102.0", matrix)
        self.assertIn("90.0–110.0", matrix)
        self.assertIn("건조물 기준", matrix)
        self.assertIn("표시량 기준", matrix)
        for title in ("제품 후보 · 함량·제형 확인", "근거 원문 · 판본 · 상세 조건", "개별 자료 · 상세 비교"):
            disclosure = next(item for item in page.expander if item.label == title)
            self.assertFalse(disclosure.proto.expanded, f"{title} should not crowd the primary comparison")
        self.assertEqual(page.session_state[STATE_KEY], before)

    def test_country_overview_also_opens_with_linked_criteria_instead_of_identity_only_cards(self):
        page = start("타이레놀", page_key="reference")
        info = page.session_state["reference_lookup"]
        self.assertIn(API, info["selected_reference_ids"])
        self.assertIn(TABLET, info["selected_reference_ids"])
        self.assertIn("98.0–102.0", graphic(page, "matrix"))
        self.assertIn("90.0–110.0", graphic(page, "matrix"))
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_exact_finished_name_variants_and_ingredient_aliases_reach_same_cited_pair(self):
        for query in ("타이레놀정 500mg", "타이레놀정500밀리그람", "Tylenol", "Acetaminophen", "파라세타몰"):
            with self.subTest(query=query):
                page = start(query)
                selected = set(summary(page)["selected_reference_ids"])
                self.assertIn(API, selected)
                self.assertIn(TABLET, selected)
                self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_method_source_and_test_switching_do_not_seed_or_clear_existing_user_input(self):
        page = start("타이레놀")
        before = deepcopy(page.session_state[STATE_KEY])
        page.pills(key=widget_key(page, "source")).set_value(TABLET)
        run(page)
        self.assertEqual(page.session_state[STATE_KEY], before)
        self.assertEqual(page.pills(key=widget_key(page, "source")).value, TABLET)
        settings = graphic(page, "settings")
        self.assertIn('data-reference="' + TABLET + '"', settings)
        self.assertIn('data-test="assay"', settings)
        self.assertIn("90.0–110.0", settings)
        self.assertIn("공개 정의 · 상세조건은 각조 원문 확인", settings)
        self.assertIn('<img class="msv-route-asset"', settings)
        self.assertNotIn('<svg', settings)
        self.assertEqual(page.selectbox(key=widget_key(page, "test")).value, "assay")

    def test_explicit_monograph_open_keeps_brand_identity_separate_and_archives_existing_workspace(self):
        page = start("타이레놀")
        before = deepcopy(page.session_state[STATE_KEY])
        page.pills(key=widget_key(page, "source")).set_value(TABLET)
        run(page)
        page.button(key=PREFIX + "_open_" + TABLET).click()
        run(page)
        self.assertEqual(page.session_state["active_page"], "method")
        actual = page.session_state[STATE_KEY]
        self.assertEqual(actual["product"]["reference_key"], TABLET)
        self.assertNotIn("Tylenol", actual["product"]["name"])
        self.assertIn("90.0–110.0", actual["tests"]["assay"]["specification"])
        self.assertEqual(actual["tests"]["assay"]["procedure"], "")
        self.assertEqual(actual["tests"]["assay"]["applicability"], "pending")
        self.assertEqual(actual["product"]["dosage_form"], "Tablet")
        self.assertEqual(actual["tests"]["assay"]["reference_default_context"]["form"], "oral_solid")
        self.assertFalse(actual["tests"]["assay"].get("reference_default_scope_changed"))
        self.assertFalse(actual["tests"]["assay"].get("reference_default_profile_mismatch"))
        self.assertIsNone(actual["tests"]["assay"]["evidence_review"])
        self.assertIsNone(actual["tests"]["assay"]["experiment_review"])
        self.assertEqual(page.session_state["analytical_method_archives"][-1], before)

    def test_opening_selected_water_test_keeps_that_test_in_the_compact_method_workspace(self):
        page = start("텔미사르탄")
        page.selectbox(key=widget_key(page, "api")).set_value(TELMI)
        run(page)
        page.pills(key=widget_key(page, "source")).set_value(TELMI)
        run(page)
        page.selectbox(key=widget_key(page, "test")).set_value("water")
        run(page)
        self.assertIn('data-test="water"', graphic(page, "settings"))
        page.button(key=PREFIX + "_open_" + TELMI).click()
        run(page)
        self.assertEqual(page.session_state["active_page"], "method")
        actual = page.session_state[STATE_KEY]
        self.assertEqual(actual["product"]["reference_key"], TELMI)
        self.assertEqual(actual["active_method_test"], "water")
        self.assertEqual(actual["active_calculation_test"], "water")
        self.assertEqual(page.pills(key="am_simple_test").value, "water")
        self.assertIn("1.5", actual["tests"]["water"]["specification"])
        self.assertEqual(actual["tests"]["water"]["applicability"], "pending")
        self.assertEqual(actual["product"]["form"], "", "A drug-substance catalog label must not become a substance form")
        for record in actual["tests"].values():
            self.assertFalse(record.get("reference_default_scope_changed"))
            self.assertFalse(record.get("reference_default_profile_mismatch"))
        self.assertFalse(any("원래 대상·시장·제형과 현재 범위가 다릅니다" in notice.value for notice in page.warning))

    def test_direct_reference_start_and_compact_autosetup_do_not_misfill_api_form(self):
        page = start("텔미사르탄")
        page.button(key="method_reference_start_" + TELMI).click()
        run(page)
        actual = page.session_state[STATE_KEY]
        self.assertEqual(page.session_state["active_page"], "method")
        self.assertEqual(actual["product"]["reference_key"], TELMI)
        self.assertEqual(actual["product"]["dosage_form"], "Drug substance")
        self.assertEqual(actual["product"]["form"], "")
        self.assertEqual(actual["compendial_setup"]["status"], "source_ready")
        for record in actual["tests"].values():
            self.assertFalse(record.get("reference_default_scope_changed"))
            self.assertFalse(record.get("reference_default_profile_mismatch"))
        self.assertFalse(any("원래 대상·시장·제형과 현재 범위가 다릅니다" in notice.value for notice in page.warning))

    def test_genuinely_changed_substance_form_still_warns_and_retains_the_original_values(self):
        page = start("텔미사르탄")
        page.button(key="method_reference_start_" + TELMI).click()
        run(page)
        changed = deepcopy(page.session_state[STATE_KEY])
        literal = changed["tests"]["assay"]["specification"]
        changed["product"]["form"] = "Synthetic different salt or hydrate"
        page.session_state[STATE_KEY] = changed
        page.toggle(key="am_advanced_mode").set_value(True)
        run(page)
        record = page.session_state[STATE_KEY]["tests"]["assay"]
        self.assertEqual(record["specification"], literal)
        self.assertTrue(record["reference_default_scope_changed"])
        self.assertTrue(any(notice.value == record["reference_default_scope_warning"] for notice in page.warning))
        self.assertEqual(record["applicability"], "pending")

    def test_invalid_restored_source_and_test_state_are_replaced_before_rendering(self):
        page = start("타이레놀")
        before = deepcopy(page.session_state[STATE_KEY])
        # A server callback restores stale state before the next script run.
        # Mutating the previous AppTest tree directly would fail in its own
        # widget serialiser before the application's guards could execute.
        page.button(key="_fixture_invalid_restore").click()
        run(page)
        self.assertIn(API, summary(page)["selected_reference_ids"])
        self.assertEqual(page.pills(key=widget_key(page, "source")).value, API)
        self.assertEqual(page.selectbox(key=widget_key(page, "test")).value, "assay")
        self.assertNotIn("synthetic-invalid", graphic(page, "settings"))
        self.assertEqual(page.session_state[STATE_KEY], before)

    def test_single_active_brand_does_not_offer_combination_product_monograph(self):
        page = start("Micardis")
        ids = summary(page)["linked_reference_ids"]
        self.assertIn(TELMI, ids)
        self.assertIn(TELMI_TABLET, ids)
        self.assertNotIn(COMBINATION, ids)
        self.assertIn('data-reference="' + TELMI_TABLET + '"', graphic(page, "matrix"))
        self.assertNotIn('data-reference="' + COMBINATION + '"', graphic(page, "matrix"))

    def test_combination_brand_uses_combination_tablet_reference_and_preserves_member_api_scope(self):
        page = start("트윈스타 40/5")
        ids = summary(page)["linked_reference_ids"]
        self.assertIn(COMBINATION, ids)
        self.assertNotIn(TELMI_TABLET, ids)
        self.assertIn(COMBINATION, summary(page)["selected_reference_ids"])
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_new_imported_product_identity_links_through_its_actual_ingredient_and_form(self):
        base = next(record for record in STARTER_CATALOG if record.key == "kr-tylenol-500-202106092")
        imported = replace(base, key="synthetic-imported-brand", name=Localized("합성검증제품", "Synthetic imported product"), aliases=("합성검증제품",))
        page = start("합성검증제품", imported=(imported,))
        self.assertIn(API, summary(page)["linked_reference_ids"])
        self.assertIn(TABLET, summary(page)["linked_reference_ids"])
        self.assertIn(TABLET, summary(page)["selected_reference_ids"])
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_unknown_query_cannot_keep_previous_graph_or_source_selection(self):
        page = start("타이레놀")
        self.assertIn(TABLET, summary(page)["linked_reference_ids"])
        search(page, "합성미등록대상")
        self.assertNotIn("90.0–110.0", html(page))
        self.assertNotIn("98.0–102.0", html(page))
        self.assertFalse(summary(page).get("linked_reference_ids"))
        self.assertFalse(summary(page).get("selected_reference_ids"))
        self.assertNotIn('<section class="msv-settings"', html(page))
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_new_query_replaces_stale_source_and_test_widgets(self):
        page = start("타이레놀")
        old_api_id = page.selectbox(key=widget_key(page, "api")).proto.id
        old_product_id = page.selectbox(key=widget_key(page, "product")).proto.id
        page.pills(key=widget_key(page, "source")).set_value(TABLET)
        run(page)
        old_source_id = page.pills(key=widget_key(page, "source")).proto.id
        old_test_id = page.selectbox(key=widget_key(page, "test")).proto.id
        self.assertIn('data-reference="' + TABLET + '"', graphic(page, "settings"))
        search(page, "텔미사르탄")
        self.assertNotIn(TABLET, summary(page)["linked_reference_ids"])
        api_picker = page.selectbox(key=widget_key(page, "api"))
        product_picker = page.selectbox(key=widget_key(page, "product"))
        source_picker = page.pills(key=widget_key(page, "source"))
        test_picker = page.selectbox(key=widget_key(page, "test"))
        # Streamlit 1.68 preserves keyed frontend widget state even when its
        # backend value is popped. New query contexts must therefore produce
        # different wire IDs, so the client mounts the new source labels too.
        self.assertNotEqual(api_picker.proto.id, old_api_id)
        self.assertNotEqual(product_picker.proto.id, old_product_id)
        self.assertNotEqual(source_picker.proto.id, old_source_id)
        self.assertNotEqual(test_picker.proto.id, old_test_id)
        self.assertEqual(api_picker.value, TELMI)
        self.assertEqual(product_picker.value, TELMI_TABLET)
        self.assertEqual(source_picker.value, TELMI)
        self.assertEqual(test_picker.value, "assay")
        self.assertIn('data-reference="' + source_picker.value + '"', graphic(page, "settings"))
        self.assertIn('data-test="' + test_picker.value + '"', graphic(page, "settings"))
        self.assertIn('data-reference="' + api_picker.value + '"', graphic(page, "matrix"))
        self.assertIn('data-reference="' + product_picker.value + '"', graphic(page, "matrix"))
        self.assertNotIn('data-reference="' + API + '"', graphic(page, "matrix"))
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_changing_source_replaces_the_test_control_and_keeps_graph_values_in_sync(self):
        page = start("텔미사르탄")
        page.selectbox(key=widget_key(page, "test")).set_value("water")
        run(page)
        before_test_id = page.selectbox(key=widget_key(page, "test")).proto.id
        self.assertIn('data-test="water"', graphic(page, "settings"))
        page.pills(key=widget_key(page, "source")).set_value(TELMI_TABLET)
        run(page)
        test_picker = page.selectbox(key=widget_key(page, "test"))
        self.assertNotEqual(test_picker.proto.id, before_test_id)
        self.assertEqual(test_picker.value, "assay")
        self.assertEqual(page.pills(key=widget_key(page, "source")).value, TELMI_TABLET)
        self.assertIn('data-reference="' + TELMI_TABLET + '"', graphic(page, "settings"))
        self.assertIn('data-test="assay"', graphic(page, "settings"))
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_both_languages_keep_scoped_criteria_and_pending_approval(self):
        for lang in ("ko", "en"):
            with self.subTest(lang=lang):
                page = start("Tylenol", lang=lang)
                self.assertIn(API, summary(page)["selected_reference_ids"])
                self.assertIn(TABLET, summary(page)["selected_reference_ids"])
                self.assertIn("98.0–102.0", visible(page))
                self.assertIn("90.0–110.0", visible(page))
                self.assertEqual(page.session_state[STATE_KEY], workspace())
                self.assertFalse(any(record["applicability"] == "confirmed" for record in page.session_state[STATE_KEY]["tests"].values()))

    def test_motion_toggle_reaches_both_primary_graphics(self):
        page = start("타이레놀")
        self.assertIn('data-animate="true"', graphic(page, "matrix"))
        page.toggle(key="vcc_motion").set_value(False)
        run(page)
        for kind in ("matrix", "settings"):
            self.assertIn('data-animate="false"', graphic(page, kind))
            self.assertNotIn('data-animate="true"', graphic(page, kind))


if __name__ == "__main__":
    unittest.main(verbosity=2)
