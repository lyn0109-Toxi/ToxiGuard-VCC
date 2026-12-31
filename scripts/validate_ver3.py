from __future__ import annotations

from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "streamlit_app.py"


class RenderedHTMLText(HTMLParser):
    """Collect text nodes while ignoring stylesheet and script bodies."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "template"}:
            self.hidden_depth += 1
        elif tag == "br" and not self.hidden_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "template"} and self.hidden_depth:
            self.hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.hidden_depth:
            self.parts.append(data)


def collect_visible_text(page: AppTest) -> str:
    blocks: list[str] = []
    for collection_name in [
        "title",
        "header",
        "subheader",
        "markdown",
        "info",
        "warning",
        "success",
        "error",
        "caption",
        "button",
        "selectbox",
        "number_input",
        "text_input",
        "text_area",
        "metric",
        "dataframe",
        "data_editor",
    ]:
        collection = getattr(page, collection_name, [])
        blocks += [getattr(item, "value", "") for item in collection]
        blocks += [getattr(item, "label", "") for item in collection]
    for element in page.get("html"):
        parser = RenderedHTMLText()
        parser.feed(element.proto.body)
        parser.close()
        blocks.append("".join(parser.parts))
    blocks += [expander.label for expander in page.get("expander")]
    return "\n".join(str(block) for block in blocks if block is not None and str(block))


def assert_no_exception(page: AppTest) -> None:
    if page.exception:
        raise AssertionError(page.exception)


def query_param(page: AppTest, key: str) -> str:
    value = page.query_params.get(key, "")
    return str(value[0] if isinstance(value, list) and value else value)


def assert_current_page(page: AppTest, expected: str) -> None:
    assert_no_exception(page)
    if page.session_state["active_page"] != expected:
        raise AssertionError(f"Expected active page {expected}, got {page.session_state['active_page']}")
    if query_param(page, "page") != expected:
        raise AssertionError(f"Navigation did not synchronize the URL to {expected}")
    if expected == "studio":
        if any(item.key == "detail_page_widget" for item in page.selectbox):
            raise AssertionError("The independent studio must not show the legacy detail selector")
        if page.button(key="rvs_home").disabled:
            raise AssertionError("The studio must provide a working route back to the landing")
    elif page.selectbox(key="detail_page_widget").value != expected:
        raise AssertionError(f"Detailed page selector did not synchronize to {expected}")


def assert_landing_and_entry() -> AppTest:
    default = AppTest.from_file(str(APP)).run(timeout=30)
    assert_no_exception(default)
    if default.radio(key="language_choice").value != "en":
        raise AssertionError("A fresh landing must default to English")
    if default.button(key="landing_enter_button").label != "Start document review":
        raise AssertionError("Default landing must expose an English start action")
    default.button(key="landing_enter_button").click().run(timeout=30)
    assert_current_page(default, "intake")
    if default.session_state["lang"] != "en":
        raise AssertionError("Default English must persist into the workbench")

    landing = AppTest.from_file(str(APP))
    landing.query_params["lang"] = "ko"
    landing.run(timeout=30)
    assert_no_exception(landing)
    text = collect_visible_text(landing)
    # Test that purpose and results are readable text, without tying the test to
    # one exact headline or a decorative image/CSS implementation.
    if not all(fragment in text for fragment in ("CMC", "CTD", "검토")):
        raise AssertionError("Landing must explain its CMC/CTD review purpose in Korean")
    for key in ("landing_enter_button", "landing_validation_button", "landing_preview_button"):
        button = landing.button(key=key)
        if button.disabled or not re.search(r"[가-힣]", button.label):
            raise AssertionError(f"Landing action {key} must be enabled with a Korean accessible label")
    landing.button(key="landing_enter_button").click().run(timeout=30)
    assert_current_page(landing, "intake")
    if landing.session_state["lang"] != "ko":
        raise AssertionError("Entry must retain explicitly selected Korean")
    if "intake_editor" not in {getattr(item, "key", None) for item in landing.get("dataframe")}:
        # AppTest versions can expose data_editor as an unknown element. Its
        # registered state proves the intake editor has actually been rendered.
        if "intake_editor" not in landing.session_state:
            raise AssertionError("The primary start action did not open intake editing")

    preview = AppTest.from_file(str(APP))
    preview.query_params["lang"] = "ko"
    preview.run(timeout=30)
    preview.button(key="landing_preview_button").click().run(timeout=30)
    assert_current_page(preview, "response")
    if "검토 메모 미리보기" not in collect_visible_text(preview):
        raise AssertionError("The preview action did not open the reusable result")

    validation = AppTest.from_file(str(APP)).run(timeout=30)
    validation.button(key="landing_validation_button").click().run(timeout=30)
    assert_current_page(validation, "validation")
    if validation.number_input(key="ext_prep_assay_weighed").value != 25.0:
        raise AssertionError("Direct validation entry did not expose the existing calculation controls")

    english = AppTest.from_file(str(APP))
    english.query_params["lang"] = "en"
    english.run(timeout=30)
    assert_no_exception(english)
    if re.search(r"[가-힣]", english.button(key="landing_enter_button").label):
        raise AssertionError("An explicit English URL must render English entry actions")
    english.button(key="landing_enter_button").click().run(timeout=30)
    assert_current_page(english, "intake")
    if english.session_state["lang"] != "en":
        raise AssertionError("Entry must retain an explicitly chosen language")
    return landing


def reference_matrix_rows(markup: str) -> dict[str, dict[str, tuple[str, ...]]]:
    matrices = {}
    for kind, table in re.findall(r'<table\b[^>]*data-kind="(api|product)"[^>]*>(.*?)</table>', markup, flags=re.S):
        assert kind not in matrices
        assert re.findall(r'<th\b[^>]*data-region="([A-Z]{2})"', table) == ["KR", "US", "EU"]
        rows = {}
        for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, flags=re.S):
            cells = re.findall(r'<td\b[^>]*>(.*?)</td>', row, flags=re.S)
            if not cells:
                continue
            header = re.search(r'<th\b[^>]*>(.*?)</th>', row, flags=re.S)
            assert header is not None and len(cells) == 3
            states = tuple(" ".join(re.findall(r'\bref-status-(both|criterion|method|mentioned|unknown)\b', cell))
                           for cell in cells)
            assert all(states)
            parser = RenderedHTMLText()
            parser.feed(header.group(1))
            parser.close()
            test = "".join(parser.parts).strip()
            assert test not in rows
            rows[test] = states
        matrices[kind] = rows
    return matrices


def assert_live_reference_lookup() -> None:
    from io import BytesIO
    import json
    from urllib.parse import parse_qs, urlsplit

    from reference_source_import import search_fda_products

    data = {"results": [{"application_number": "ANDA099123", "products": [
        {"brand_name": "Example Statin", "product_number": "001", "dosage_form": "TABLET",
         "active_ingredients": [{"name": "EXAMPLEATE CALCIUM", "strength": "10 MG"}]},
        {"brand_name": "Unrelated Product", "product_number": "002", "dosage_form": "TABLET",
         "active_ingredients": [{"name": "UNRELATED", "strength": "15 MG"}]},
    ]}]}
    with patch("reference_source_import.urlopen", return_value=BytesIO(json.dumps(data).encode())) as fetch:
        records = search_fda_products("exampleate calcium")
    query = parse_qs(urlsplit(fetch.call_args.args[0]).query)
    assert 'products.active_ingredients.name:"exampleate calcium"' in query["search"][0]
    assert len(records) == 1 and records[0].name.en == "Example Statin"
    assert not records[0].methods

    with patch("reference_source_import.urlopen", return_value=BytesIO(json.dumps(data).encode())) as fetch:
        records = search_fda_products("Example Statin 10")
    query = parse_qs(urlsplit(fetch.call_args.args[0]).query)
    assert 'products.brand_name:"Example Statin"' in query["search"][0]
    assert len(records) == 1 and records[0].strength == "10 MG"

    page = AppTest.from_file(str(APP))
    page.query_params["lang"] = "ko"
    with patch("fda_reference_ui._live_fda", return_value=records) as live:
        page.run(timeout=30)
        page.text_input(key="landing_reference_query").set_value("exampleate calcium")
        next(button for button in page.button if button.label == "기시법·기준 비교").click().run(timeout=30)
        assert_current_page(page, "reference")
        text = collect_visible_text(page)
        assert "Example Statin" in text and "공개 자료에서 미확인" in text
        assert "Unrelated Product" not in text
        page.run(timeout=30)
        assert live.call_count == 1

    with patch("fda_reference_ui._live_fda", side_effect=OSError), patch("fda_reference_ui._live_rxnorm"):
        page.text_input(key="reference_query_input").set_value("fluconazole")
        page.button(key="reference_search").click().run(timeout=30)
        assert_current_page(page, "reference")
        text = collect_visible_text(page)
        assert "2019년 FDA 보관본" in text and "FLUCONAZOLE" in text
        assert "실시간 조회에 연결하지 못했습니다" in text


def assert_workspace_ingredient_lookup() -> None:
    from analytical_workspace import new_workspace, select_tests
    from fda_product_import import parse_fda_products

    workspace = new_workspace()
    workspace["product"].update(name="telmisartan", api_name="telmisartan")
    select_tests(workspace, ["assay"])
    workspace["tests"]["assay"]["specification"] = "Existing workspace specification"
    workspace["tests"]["assay"]["procedure"] = "Existing workspace procedure"

    imported = parse_fda_products(
        b"ApplNo\tProductNo\tForm\tStrength\tDrugName\tActiveIngredient\n"
        b"042123\t001\tTABLET;ORAL\t25 MG\tExample Brand\tExample Ingredient\n"
    )
    page = AppTest.from_file(str(APP))
    page.query_params.update({"enter": "1", "page": "method", "lang": "ko"})
    page.session_state["analytical_method_workspace"] = workspace
    page.session_state["reference_imported"] = imported
    # Exercise the full search/editor workflow explicitly; compact setup is the
    # default entry and has its own input-to-defaults integration tests.
    page.session_state["analytical_workspace_advanced"] = True
    page.run(timeout=30)
    assert_current_page(page, "method")
    before = deepcopy(page.session_state["analytical_method_workspace"])

    def search(widget: str, query: str) -> None:
        page.text_input(key=widget).set_value(query)
        next(button for button in page.button if button.label == "원료 검색").click().run(timeout=30)
        assert_current_page(page, "method")

    def reference_details() -> str:
        return "\n".join(element.proto.body for element in page.get("html")
                         if 'class="ref-test-detail"' in element.proto.body or 'class="ref-identity"' in element.proto.body
                         or 'class="ref-card ref-identity"' in element.proto.body)

    search("am_guide_chemical", "텔미사르탄")
    assert page.radio(key="am_reference_ingredient").value is None
    assert not reference_details()
    page.radio(key="am_reference_ingredient").set_value("telmisartan").run(timeout=30)
    assert all(value in reference_details() for value in ("98.0–101.0%", "98.0–102.0%", "비수 전위차적정"))

    search("am_guide_chemical", "Amlodipine")
    options = page.radio(key="am_reference_ingredient").options
    assert len(options) == 2 and all("Telmisartan" not in option for option in options)
    page.radio(key="am_reference_ingredient").set_value("amlodipine besylate").run(timeout=30)
    # The newly cited USP public definition supplies the anhydrous assay
    # range, while detailed procedures and product applicability stay pending.
    assert all(value in reference_details() for value in ("97.0–102.0%", "무수물", "doi.usp.org"))
    assert "미확인" in collect_visible_text(page)
    assert "비수 전위차적정" not in reference_details()

    page.radio(key="am_guide_type").set_value(1).run(timeout=30)
    page.text_input(key="am_guide_maker").set_value("Pfizer")
    search("am_guide_product", "tyrenol")
    text = collect_visible_text(page)
    assert "일치하는 원료를 찾지 못했습니다" in text and "Tylenol" in text
    assert all(widget.key != "am_reference_ingredient" for widget in page.radio)
    search("am_guide_product", "Tylenol")
    page.radio(key="am_reference_ingredient").set_value("acetaminophen").run(timeout=30)
    text = reference_details()
    assert all(value in text for value in ("98.0–102.0%", "Kenvue Brands LLC", "이 출처에서 미확인"))
    assert "비수 전위차적정" not in text

    search("am_guide_product", "Example Brand")
    page.radio(key="am_reference_ingredient").set_value("example ingredient").run(timeout=30)
    assert_current_page(page, "method")
    text = collect_visible_text(page)
    assert "Example Brand" in text and "이 원료의 허용기준과 시험방법은 현재 수록된 자료에서 미확인입니다." in text
    assert page.session_state["analytical_method_workspace"] == before


def assert_public_dmf_lists() -> None:
    from dmf_reference import parse_dmf_file

    quarterly = (
        b"DMF#,STATUS,TYPE,SUBMIT DATE,HOLDER,SUBJECT\n"
        b"000191,A,2,,Example Holder,Example Substance\n"
        b"000192,A,20,,Not Type II,Example Substance\n"
    )
    reference = (
        b"Appl Type/Number,Holder,Subject,Payment Date,Completeness Assessment Review Date\n"
        b"MF 000191,Example Holder,Example Substance,,\n"
    )
    assert set(parse_dmf_file(quarterly)) == {"000191"}
    assert parse_dmf_file(reference, reference_list=True) == {"000191"}
    try:
        parse_dmf_file(quarterly, reference_list=True)
    except ValueError:
        pass
    else:
        raise AssertionError("Quarterly DMF list accepted as the ANDA reference list")


def assert_public_reference_search() -> None:
    page = AppTest.from_file(str(APP))
    page.query_params["lang"] = "ko"
    page.run(timeout=30)
    page.text_input(key="landing_reference_query").set_value(" 텔미사르탄 ")
    next(button for button in page.button if button.label == "기시법·기준 비교").click().run(timeout=30)
    assert_current_page(page, "reference")
    assert page.session_state["reference_query"] == "텔미사르탄"
    texts = collect_visible_text(page)
    assert all(country in texts for country in ("대한민국", "미국", "유럽연합"))
    assert "트윈스타" in texts
    assert all(widget.key != "reference_country_test" for widget in page.selectbox)
    overview_html = [element.proto.body for element in page.get("html")]
    summary = next(element for element in overview_html if '<section class="ref-criteria-summary"' in element)
    assert "국가·지역별 허용기준" in summary
    assert summary.index("<h4>대한민국</h4>") < summary.index("98.0–101.0%") < summary.index("<h4>미국</h4>")
    assert summary.index("<h4>미국</h4>") < summary.index("98.0–102.0%")
    assert "허용기준은 국가·지역과 적용 범위에 따라 다를 수 있습니다." in summary
    assert "<h3>원료</h3>" in summary and "<h3>완제</h3>" in summary
    assert 'href="https://www.mfds.go.kr/' in summary and 'href="https://doi.usp.org/' in summary
    overview_cards = [element for element in overview_html if '<article class="ref-overview"' in element]
    korean_api = next(card for card in overview_cards if "텔미사르탄 원료 · 대한민국약전" in card)
    us_api = next(card for card in overview_cards if "텔미사르탄 원료 · USP–NF" in card)
    matrix = next(element for element in overview_html if '<section class="ref-test-matrix"' in element)
    assert overview_html.index(summary) < overview_html.index(matrix) < min(overview_html.index(card) for card in overview_cards)
    assert reference_matrix_rows(matrix) == {
        "api": {
            "확인": ("method", "unknown", "unknown"),
            "함량": ("both", "criterion", "unknown"),
            "유연물질": ("both", "unknown", "unknown"),
            "건조감량": ("both", "unknown", "unknown"),
        },
        "product": {
            # The cited 2017 tablet reference now supplies US method text.
            # Definition previews and FDA procedural references retain their
            # own coverage badges; these do not establish KR brand approval.
            "확인": ("unknown", "both", "method"),
            "함량": ("unknown", "both criterion", "method"),
            "분해산물": ("unknown", "unknown", "method"),
            "제제균일성": ("unknown", "both", "method"),
            "용출": ("unknown", "both method", "mentioned"),
            "유기불순물": ("unknown", "both", "unknown"),
        },
    }
    assert korean_api.index("<dt>허용기준</dt>") < korean_api.index("<dt>시험방법 요약</dt>")
    assert "98.0–101.0%" in korean_api and "98.0–102.0%" not in korean_api
    assert "98.0–102.0%" in us_api and "98.0–101.0%" not in us_api
    assert all(field in korean_api for field in ("비수 전위차적정", "IR 표준품 비교", "LC–UV", "105 °C", "≤1.5%"))
    assert "방법 요약·기준 수록" in korean_api and "기준만 수록" in us_api
    assert "이 출처에서 미확인" in us_api
    assert 'href="https://www.mfds.go.kr/' in korean_api
    assert 'href="https://doi.usp.org/USPNF/USPNF_M80812_05_01.html"' in us_api
    assert not page.file_uploader and not page.multiselect
    assert re.search(r'<details class="ref-test-detail"><summary>[^<]*<strong>함량</strong>.*?98.0–101.0%.*?</summary>', korean_api)
    assert "비수 전위차적정" not in re.findall(r"<summary>.*?</summary>", korean_api)[0]
    assert 'class="ref-test-detail" open' not in korean_api

    page.button(key="reference_open_kr-twynsta-40-5").click().run(timeout=30)
    assert_current_page(page, "reference_review")
    assert page.multiselect(key="reference_comparison").value == ["kr-twynsta-40-5"]
    page.multiselect(key="reference_comparison").set_value(["kr-telmisartan-api", "us-telmisartan-api-usp"]).run(timeout=30)
    assert_current_page(page, "reference_review")
    texts = collect_visible_text(page)
    assert "98.0–101.0%" in texts and "98.0–102.0%" in texts
    assert "비수 전위차적정" in texts and "이 출처에서 미확인" in texts
    review_html = [element.proto.body for element in page.get("html")]
    review_summary = next(element for element in review_html if '<section class="ref-criteria-summary"' in element)
    review_matrix = next(element for element in review_html if '<section class="ref-test-matrix"' in element)
    assay = next(element for element in review_html if "비수 전위차적정" in element)
    assert review_html.index(review_summary) < review_html.index(review_matrix) < review_html.index(assay)
    assert reference_matrix_rows(review_matrix)["api"]["함량"] == ("both", "criterion", "unknown")
    assert "98.0–101.0%" in review_summary and "98.0–102.0%" in review_summary
    assert assay.index("<dt>허용기준</dt>") < assay.index("<dt>시험방법 요약</dt>")

    page.multiselect(key="reference_comparison").set_value(["kr-telmisartan-api"]).run(timeout=30)
    page.text_input(key="reference_review_query_input").set_value("Twynsta")
    page.button(key="reference_review_search").click().run(timeout=30)
    assert_current_page(page, "reference_review")
    assert page.multiselect(key="reference_comparison").value == ["kr-telmisartan-api"]
    page.multiselect(key="reference_comparison").set_value(["kr-telmisartan-api", "us-twynsta-022401"]).run(timeout=30)
    assert "관할 또는 원료·완제 범위가 다릅니다" in collect_visible_text(page)

    # These synthetic rows exercise the upload workflow without requiring network access.
    product_data = (
        b"ApplNo\tProductNo\tForm\tStrength\tDrugName\tActiveIngredient\n"
        b"999999\t001\tTABLET;ORAL\tEQ 5MG BASE;40MG\tTESTBRAND\tTESTINGREDIENT;ANOTHER INGREDIENT\n"
        b"999999\t002\tTABLET;ORAL\tEQ 5MG BASE;80MG\tTESTBRAND\tTESTINGREDIENT;ANOTHER INGREDIENT\n"
    )
    page.file_uploader(key="reference_fda_upload").set_value(("Products.txt", product_data, "text/plain"))
    page.run(timeout=30)
    assert "reference_imported" not in page.session_state
    page.button(key="reference_fda_load").click().run(timeout=30)
    page.multiselect(key="reference_comparison").set_value([]).run(timeout=30)
    page.radio(key="language_choice").set_value("en").run(timeout=30)
    page.text_input(key="reference_review_query_input").set_value("TESTBRAND 40/5")
    page.button(key="reference_review_search").click().run(timeout=30)
    assert_current_page(page, "reference_review")
    texts = collect_visible_text(page)
    assert "TESTBRAND" in texts and "Unconfirmed in this source" in texts
    assert "TESTINGREDIENT" in texts and "Product no. 001" in texts and "Product no. 002" not in texts
    page.button(key="reference_fda_remove").click().run(timeout=30)
    assert_current_page(page, "reference_review")
    assert "No matches." in collect_visible_text(page)
    assert "reference_imported" not in page.session_state

    page.button(key="reference_back_to_countries").click().run(timeout=30)
    assert_current_page(page, "reference")
    assert query_param(page, "lang") == "en" and not page.file_uploader
    assert page.text_input(key="reference_query_input").value == "텔미사르탄"
    assert all(widget.key != "reference_country_test" for widget in page.selectbox)
    assert "Acceptance criteria by country or region" in collect_visible_text(page)
    english_matrix = next(element.proto.body for element in page.get("html") if '<section class="ref-test-matrix"' in element.proto.body)
    assert reference_matrix_rows(english_matrix)["product"]["Dissolution"] == ("unknown", "both method", "mentioned")
    assert "Assay" in reference_matrix_rows(english_matrix)["api"]
    page.button(key="reference_home").click().run(timeout=30)
    assert_no_exception(page)
    assert page.text_input(key="landing_reference_query").value == "텔미사르탄"

    page.button(key="landing_extract_button").click().run(timeout=30)
    assert_current_page(page, "extract")
    assert [widget.key for widget in page.file_uploader] == ["doc_extraction_upload"]
    receipt = deepcopy(page.session_state["customer_document_intake"])
    fixture = b"Drug substance: Test Compound\nStorage conditions: 25 C\n"
    page.file_uploader(key="doc_extraction_upload").set_value(("reference.txt", fixture, "text/plain"))
    page.run(timeout=30)
    assert "standalone_document_extraction" not in page.session_state
    page.button(key="doc_extraction_submit").click().run(timeout=30)
    assert_current_page(page, "extract")
    result = page.session_state["standalone_document_extraction"]
    assert result["name"] == "reference.txt" and result["result"]["status"] == "ok"
    assert any("Test Compound" in unit["text"] for unit in result["result"]["units"])
    assert page.session_state["customer_document_intake"] == receipt


def assert_product_reference_scope() -> None:
    page = AppTest.from_file(str(APP))
    page.query_params["lang"] = "ko"
    page.run(timeout=30)
    page.text_input(key="landing_reference_query").set_value("텔미사르탄")
    next(button for button in page.button if button.label == "기시법·기준 비교").click().run(timeout=30)
    assert_current_page(page, "reference")
    page.text_input(key="reference_query_input").set_value("트윈스타 40/5")
    page.button(key="reference_search").click().run(timeout=30)
    assert_current_page(page, "reference")
    assert all(widget.key != "reference_country_test" for widget in page.selectbox)
    assert "관련 원료 근거" in collect_visible_text(page)

    overview_html = [element.proto.body for element in page.get("html")]
    summaries = [element for element in overview_html if '<section class="ref-criteria-summary"' in element]
    direct = next(section for section in summaries if "국가·지역별 허용기준" in section)
    related = next(section for section in summaries if "관련 원료 허용기준" in section)
    assert "<h3>완제</h3>" in direct and "<h3>원료</h3>" in related
    assert "공개 자료에서 미확인" in direct and "98.0–101.0%" not in direct and "98.0–102.0%" not in direct
    assert "98.0–101.0%" in related and "98.0–102.0%" in related

    cards = [element for element in overview_html if '<article class="ref-overview"' in element]
    matrix = next(element for element in overview_html if '<section class="ref-test-matrix"' in element)
    matrices = reference_matrix_rows(matrix)
    assert "관련 원료 시험 항목 비교" in matrix and set(matrices) == {"api"}
    assert matrices["api"]["함량"] == ("both", "criterion", "unknown")
    assert overview_html.index(direct) < overview_html.index(related) < overview_html.index(matrix)
    assert overview_html.index(matrix) < min(overview_html.index(card) for card in cards)
    products = [card for card in cards if re.search(r"<h4>트윈스타", card)]
    assert products and all("98.0–101.0%" not in card and "98.0–102.0%" not in card for card in products)
    korean_product = next(card for card in products if "트윈스타정 · 40 mg / 5 mg" in card)
    assert "미확인" in korean_product and 'href="https://' in korean_product
    assert any("EQ 5MG BASE;40MG" in card for card in products)
    assert all("80MG" not in card and "EQ 10MG BASE" not in card for card in products)
    korean_api = next(card for card in cards if "텔미사르탄 원료 · 대한민국약전" in card)
    assert "98.0–101.0%" in korean_api and 'href="https://www.mfds.go.kr/' in korean_api

    page.button(key="reference_open_kr-telmisartan-api").click().run(timeout=30)
    assert_current_page(page, "reference_review")
    assert page.multiselect(key="reference_comparison").value == ["kr-telmisartan-api"]
    assert "비수 전위차적정" in collect_visible_text(page)


def assert_navigation_and_session_persistence(page: AppTest) -> None:
    import app as app_module

    expected_pages = {str(item["key"]) for item in app_module.NAV_ITEMS}
    if "studio" not in expected_pages:
        raise AssertionError("The review studio must remain reachable through native navigation")
    detail = page.selectbox(key="detail_page_widget")
    if len(detail.options) != len(expected_pages):
        raise AssertionError("All existing review pages must remain reachable from the detail selector")
    product = "VCC persistence fixture — 제품 A"
    intake_question = "Fixture: confirm the current source version"
    source_excerpt = "Fixture source: DMF version 7, confirmed 2026-09-28"
    page.text_input(key="profile_product").set_value(product).run(timeout=30)
    assert_no_exception(page)
    if page.session_state["profile_values"]["product"] != product:
        raise AssertionError("Product changes were not saved outside widget state")

    # AppTest does not yet provide data_editor.set_value. Supply the frontend
    # edit delta, then exercise the real editor/localization/state-save path.
    page.session_state["intake_editor"] = {
        "edited_rows": {0: {
            app_module.COLUMN_KO["Received"]: app_module.localize_value("Received", "ko"),
            app_module.COLUMN_KO["Client question"]: intake_question,
        }},
        "added_rows": [], "deleted_rows": [],
    }
    page.run(timeout=30)
    assert_no_exception(page)
    intake = page.session_state["intake_df"].copy(deep=True)
    if intake.iloc[0]["Received"] != "Received" or intake.iloc[0]["Client question"] != intake_question:
        raise AssertionError("An intake edit was not saved in canonical form")
    profile = deepcopy(page.session_state["profile_values"])

    def assert_saved() -> None:
        assert_no_exception(page)
        if page.session_state["profile_values"]["product"] != product:
            raise AssertionError("Navigation or language change reset the product profile")
        if page.session_state["profile_values"] != profile:
            raise AssertionError("Navigation or language change altered the saved product context")
        active = page.session_state["active_page"]
        if active not in {"case", "reference", "reference_review", "extract", "ctd", "trace", "studio", "sokcheong_review"} and page.text_input(key="profile_product").value != product:
            raise AssertionError("Visible workbench profile diverged from saved project")
        if active in {"trace", "studio", "sokcheong_review"}:
            if "profile_product" in {item.key for item in page.text_input}:
                raise AssertionError(f"The independent {active} page must not edit the example profile")
            from vcc_experience import COPY
            captions = {item.value for item in page.caption}
            if any(copy["sample_banner"] in captions for copy in COPY.values()):
                raise AssertionError(f"The independent {active} page must not be labelled as an example-based project")
        pd.testing.assert_frame_equal(page.session_state["intake_df"], intake, obj="Saved intake table")

    for destination in ("dashboard", "validation", "trace", "response", "intake"):
        page.button(key=f"workflow_{destination}").click().run(timeout=30)
        assert_current_page(page, destination)
        assert_saved()

    page.button(key="open_document_sources").click().run(timeout=30)
    assert_current_page(page, "documents")
    assert_saved()
    page.session_state["dmf_source_editor"] = {
        "edited_rows": {0: {app_module.COLUMN_KO["Document text / excerpt"]: source_excerpt}},
        "added_rows": [], "deleted_rows": [],
    }
    page.run(timeout=30)
    assert_no_exception(page)
    source = page.session_state["dmf_source_df"].copy(deep=True)
    if source.iloc[0]["Document text / excerpt"] != source_excerpt:
        raise AssertionError("The entered source excerpt was not saved")
    ctd = page.session_state["ctd_document_df"].copy(deep=True)

    # Switch the actual language widget rather than setting lang in state;
    # widget identity changes previously reset edited product inputs.
    for lang in ("en", "ko"):
        language_control = page.radio(key="language_choice")
        if not {"한국어", "English"}.issubset(set(language_control.options)):
            raise AssertionError("Expected readable Korean/English language choices")
        language_control.set_value(lang).run(timeout=30)
        assert_current_page(page, "documents")
        if page.session_state["lang"] != lang or query_param(page, "lang") != lang:
            raise AssertionError(f"Language selection did not persist as {lang}")
        assert_saved()
        pd.testing.assert_frame_equal(page.session_state["dmf_source_df"], source, obj="Saved source table")
        pd.testing.assert_frame_equal(page.session_state["ctd_document_df"], ctd, obj="Saved CTD table")

    # Traverse every native detail option in a single session to catch resets
    # that fresh-page smoke tests cannot detect.
    for destination in [str(item["key"]) for item in app_module.NAV_ITEMS]:
        page.selectbox(key="detail_page_widget").set_value(destination).run(timeout=30)
        assert_current_page(page, destination)
        assert_saved()
        pd.testing.assert_frame_equal(page.session_state["dmf_source_df"], source, obj="Saved source table")
        pd.testing.assert_frame_equal(page.session_state["ctd_document_df"], ctd, obj="Saved CTD table")
        if destination == "studio":
            if not page.toggle(key="rvs_presentation").value:
                raise AssertionError("The studio must initially open in presentation mode")
            page.button(key="rvs_home").click().run(timeout=30)
            assert_no_exception(page)
            page.button(key="landing_enter_button").click().run(timeout=30)
            assert_current_page(page, "intake")
            assert_saved()
            pd.testing.assert_frame_equal(page.session_state["dmf_source_df"], source, obj="Saved source table after studio")
            pd.testing.assert_frame_equal(page.session_state["ctd_document_df"], ctd, obj="Saved CTD table after studio")


def assert_calculation_inputs_survive_navigation() -> None:
    page = AppTest.from_file(str(APP))
    page.query_params.update({"enter": "1", "page": "validation", "lang": "ko"})
    page.run(timeout=30)
    assert_current_page(page, "validation")
    weighed_key = "ext_prep_assay_weighed"
    page.number_input(key=weighed_key).set_value(40.0).run(timeout=30)
    assert_no_exception(page)
    saved_calculation = dict(page.session_state["last_calc"])
    # 40 mg at 99.8%, 100 mL stock, 1 mL aliquot / 50 mL / 2 dilution.
    if abs(float(saved_calculation["final_conc"]) - 3.992) > 1e-9:
        raise AssertionError("The edited assay input did not reach the calculation")

    def assert_assay_restored() -> None:
        assert_current_page(page, "validation")
        if page.session_state["validation_test_item"] != "assay":
            raise AssertionError("Assay was not restored as the selected test")
        if page.number_input(key=weighed_key).value != 40.0:
            raise AssertionError("The assay weighing input reset after it was hidden")
        if page.session_state["last_calc"] != saved_calculation:
            raise AssertionError("Returning to assay changed the saved calculation")

    page.button(key="workflow_dashboard").click().run(timeout=30)
    assert_current_page(page, "dashboard")
    if page.session_state["last_calc"] != saved_calculation:
        raise AssertionError("Leaving validation discarded its calculation")
    page.selectbox(key="detail_page_widget").set_value("validation").run(timeout=30)
    assert_assay_restored()

    page.button(key="vcc_ext_related_substances").click().run(timeout=30)
    assert_no_exception(page)
    if page.session_state["validation_test_item"] != "related_substances":
        raise AssertionError("The test selector did not open related substances")
    page.selectbox(key="related_scope").set_value("product").run(timeout=30)
    page.number_input(key="related_mdd_mg_day").set_value(125.0).run(timeout=30)
    assert_no_exception(page)
    page.button(key="vcc_ext_assay").click().run(timeout=30)
    assert_assay_restored()
    page.button(key="vcc_ext_related_substances").click().run(timeout=30)
    assert_no_exception(page)
    if page.number_input(key="related_mdd_mg_day").value != 125.0:
        raise AssertionError("The related-substance daily dose reset after changing tests")
    page.button(key="vcc_ext_assay").click().run(timeout=30)
    assert_assay_restored()


def assert_edited_validation_criteria_and_q14_survive_navigation() -> None:
    import app as app_module
    from validation_extension import evaluate_q14_problem

    page = AppTest.from_file(str(APP))
    page.query_params.update({"enter": "1", "page": "validation", "lang": "ko"})
    page.run(timeout=30)
    assert_current_page(page, "validation")
    # Synthetic user-defined criteria exercise editable rules and both bounds;
    # these numbers are test fixtures, not proposed regulatory acceptance limits.
    page.session_state["vcc_ext_editor_assay"] = {
        "edited_rows": {0: {
            app_module.COLUMN_KO["Rule"]: "between",
            app_module.COLUMN_KO["Result"]: 0.45,
            app_module.COLUMN_KO["Lower"]: 0.5,
            app_module.COLUMN_KO["Upper"]: 0.9,
        }}, "added_rows": [], "deleted_rows": [],
    }
    page.session_state["q14_editor_assay"] = {
        "edited_rows": {0: {app_module.COLUMN_KO["Status"]: app_module.localize_value("Defined", "ko")}},
        "added_rows": [], "deleted_rows": [],
    }
    page.run(timeout=30)
    assert_no_exception(page)
    criteria = page.session_state["validation_ext_tables"]["assay"].copy(deep=True)
    q14 = page.session_state["q14_development_tables"]["assay"].copy(deep=True)
    first = criteria.iloc[0]
    if (first["Rule"], first["Lower"], first["Upper"], first["Result"]) != ("between", 0.5, 0.9, 0.45):
        raise AssertionError("Edited validation criteria did not reach the saved review table")
    if app_module.evaluate_rule(first) != "Review":
        raise AssertionError("The user-defined rule did not change the review result")
    if q14.iloc[0]["Status"] != "Defined" or evaluate_q14_problem(q14.iloc[0]) != "Review":
        raise AssertionError("A Q14 input edit must remain unverified until source review")

    page.button(key="workflow_response").click().run(timeout=30)
    assert_current_page(page, "response")
    page.button(key="workflow_validation").click().run(timeout=30)
    assert_current_page(page, "validation")
    page.button(key="vcc_ext_related_substances").click().run(timeout=30)
    assert_no_exception(page)
    page.button(key="vcc_ext_assay").click().run(timeout=30)
    assert_no_exception(page)
    pd.testing.assert_frame_equal(page.session_state["validation_ext_tables"]["assay"], criteria, obj="Edited assay acceptance criteria")
    pd.testing.assert_frame_equal(page.session_state["q14_development_tables"]["assay"], q14, obj="Edited Q14 development status")


def assert_q3d_scope_and_pde_edits_survive_navigation() -> None:
    page = AppTest.from_file(str(APP))
    page.query_params.update({"enter": "1", "page": "validation", "lang": "ko"})
    page.session_state["validation_test_item"] = "elemental_impurities"
    page.run(timeout=30)
    assert_current_page(page, "validation")
    page.radio(key="q3d_scope_mode").set_value("Full Q3D 24 elements").run(timeout=30)
    page.selectbox(key="q3d_route").set_value("Parenteral").run(timeout=30)
    page.number_input(key="q3d_daily_intake_g_day").set_value(4.0).run(timeout=30)
    assert_no_exception(page)
    if int(page.session_state["q3d_element_df"]["Include"].sum()) != 24:
        raise AssertionError("Full Q3D selection did not activate all 24 elements")
    page.session_state["q3d_element_editor"] = {
        "edited_rows": {0: {"Route PDE entered (ug/day)": 12.0, "Precision RSD (%)": 22.0}},
        "added_rows": [], "deleted_rows": [],
    }
    page.run(timeout=30)
    assert_no_exception(page)
    elements = page.session_state["q3d_element_df"].copy(deep=True)
    if elements.iloc[0]["Route PDE entered (ug/day)"] != 12.0 or elements.iloc[0]["Precision RSD (%)"] != 22.0:
        raise AssertionError("Product-specific elemental impurity edits were not saved")
    page.button(key="workflow_dashboard").click().run(timeout=30)
    assert_current_page(page, "dashboard")
    page.button(key="workflow_validation").click().run(timeout=30)
    assert_current_page(page, "validation")
    page.button(key="vcc_ext_assay").click().run(timeout=30)
    assert_no_exception(page)
    page.button(key="vcc_ext_elemental_impurities").click().run(timeout=30)
    assert_no_exception(page)
    if page.radio(key="q3d_scope_mode").value != "Full Q3D 24 elements" or page.selectbox(key="q3d_route").value != "Parenteral":
        raise AssertionError("Q3D scope or administration route reset during navigation")
    if page.number_input(key="q3d_daily_intake_g_day").value != 4.0:
        raise AssertionError("The Q3D daily intake reset during navigation")
    pd.testing.assert_frame_equal(page.session_state["q3d_element_df"], elements, obj="Product-specific Q3D edits")


def assert_related_pde_calculation_and_application_survive_navigation() -> None:
    page = AppTest.from_file(str(APP))
    page.query_params.update({"enter": "1", "page": "validation", "lang": "ko"})
    page.session_state["validation_test_item"] = "related_substances"
    page.run(timeout=30)
    assert_current_page(page, "validation")
    entries = {"related_mdd_mg_day": 125.0, "related_impurity_pde_ug_day": 50.0, "related_sample_conc_mg_ml": 0.8}
    assert not any(b.key == "apply_related_pde_ref" for b in page.button)
    page.selectbox(key="related_scope").set_value("product").run(timeout=30)
    for key, value in entries.items():
        page.number_input(key=key).set_value(value).run(timeout=30)
        assert_no_exception(page)
    assert not any(b.key == "apply_related_pde_ref" for b in page.button)
    next(w for w in page.text_input if (w.key or "").startswith("related_source_product_")).set_value("IMP-A · DEMO v1 p.2").run(timeout=30)
    next(w for w in page.number_input if (w.key or "").startswith("related_ql_product_")).set_value(0.03).run(timeout=30)
    assert page.session_state["related_pde_frame"].attrs["comparison"] == "within"
    next(w for w in page.number_input if (w.key or "").startswith("related_reporting_product_")).set_value(0.02).run(timeout=30)
    assert not any(b.key == "apply_related_pde_ref" for b in page.button)
    next(w for w in page.checkbox if (w.key or "").startswith("exposure_checked_")).check().run(timeout=30)
    frame = page.session_state["related_pde_frame"].copy(deep=True)
    assert frame.attrs["comparison"] == "above"
    target = frame[frame["Threshold"] == "Product-specific PDE/TDI"].iloc[0]
    if abs(float(target["Limit (%)"]) - 0.04) > 1e-9 or abs(float(target["Method concentration (ug/mL)"]) - 0.32) > 1e-9:
        raise AssertionError("Edited PDE/TDI inputs did not produce the expected concentration fixture")
    page.button(key="apply_related_pde_ref").click().run(timeout=30)
    assert_no_exception(page)
    if abs(page.number_input(key="ext_prep_related_substances_ref").value - 0.32) > 1e-9:
        raise AssertionError("Applying the PDE calculation did not update sample preparation")
    calculation = dict(page.session_state["last_calc"])
    page.button(key="workflow_response").click().run(timeout=30)
    assert_current_page(page, "response")
    page.button(key="workflow_validation").click().run(timeout=30)
    assert_current_page(page, "validation")
    page.button(key="vcc_ext_assay").click().run(timeout=30)
    assert_no_exception(page)
    page.button(key="vcc_ext_related_substances").click().run(timeout=30)
    assert_no_exception(page)
    for key, value in entries.items():
        if page.number_input(key=key).value != value:
            raise AssertionError(f"Related-substance input {key} reset during navigation")
    if page.session_state["last_calc"] != calculation:
        raise AssertionError("The applied PDE reference or sample preparation result reset")
    pd.testing.assert_frame_equal(page.session_state["related_pde_frame"], frame, obj="Edited PDE/TDI calculation")


def run_page(page_key: str, expected_text: list[str]) -> str:
    page = AppTest.from_file(str(APP))
    page.session_state["entered_app"] = True
    page.query_params["page"] = page_key
    page.query_params["lang"] = "ko"
    page.run(timeout=30)
    assert_current_page(page, page_key)
    text = collect_visible_text(page)
    missing = [label for label in expected_text if label not in text]
    if missing:
        raise AssertionError(f"{page_key} page is missing expected items: {missing}")
    return text


def assert_localization_schema_and_extension_idempotency() -> None:
    import app as app_module
    from validation_extension import apply_validation_extension

    # Localized editable headers must restore the exact original schema.
    # "Evidence required" used to become "Evidence needed", causing the
    # memo to crash after users visited the Korean document workspace.
    original = pd.DataFrame({column: [f"Custom value for {column}"] for column in app_module.COLUMN_KO})
    restored = app_module.delocalize_dataframe(app_module.localize_dataframe(original, "ko"), "ko")
    pd.testing.assert_frame_equal(restored, original, obj="Localized editable schema roundtrip")

    apply_validation_extension(app_module)
    names = ("initialize_state", "response_rows", "build_decision_packet")
    installed = {name: getattr(app_module, name) for name in names}
    apply_validation_extension(app_module)
    for name, function in installed.items():
        if getattr(app_module, name) is not function:
            raise AssertionError(f"Repeated extension initialization wrapped {name} again")


def assert_body_translation() -> None:
    import app as app_module

    profile = {
        "active_substance": "Naltrexone",
        "api_supplier": "API supplier / DMF holder to confirm",
        "formulation_platform": "PLGA long-acting microsphere",
        "clinical_material": "Clinical batch genealogy to confirm",
        "target_regions": "US / Korea / EU strategy to confirm",
    }
    checks = {
        "document logic": app_module.localize_dataframe(pd.DataFrame(app_module.default_document_logic_rows()), "ko"),
        "profile prompts": app_module.localize_dataframe(app_module.product_profile_prompts(profile), "ko"),
        "evidence map": app_module.localize_dataframe(pd.DataFrame(app_module.default_evidence_rows()), "ko"),
        "spec rationale": app_module.localize_dataframe(pd.DataFrame(app_module.default_spec_rows()), "ko"),
        "dmf bridge": app_module.localize_dataframe(pd.DataFrame(app_module.default_dmf_rows()), "ko"),
    }
    expected = {
        "document logic": ["API 패키지가 완제 조성", "근거 없는 기준이나 계산 오류"],
        "profile prompts": ["임상시험용 의약품에 사용된 API", "현재 DMF 버전과 공급자 commitment"],
        "evidence map": ["API 동일성, 명칭, 구조", "P.5.6 설정 근거"],
        "spec rationale": ["함량 기준이 API 역가", "무균보증 전략"],
        "dmf bridge": ["현재 DMF 버전과 holder", "완제 CQA 및 시험방법 관리"],
    }
    for label, frame in checks.items():
        text = frame.to_string()
        missing = [item for item in expected[label] if item not in text]
        if missing:
            raise AssertionError(f"{label} Korean body translation missing: {missing}")


def assert_validation_summary_requires_complete_numeric_results() -> None:
    """Native memo must not promote missing or partial fixtures to Pass."""
    from validation_extension import PROFILES

    page = AppTest.from_file(str(APP))
    page.query_params.update({"enter": "1", "page": "validation", "lang": "en"})
    page.run(timeout=30)
    assert_no_exception(page)

    def row(name, result, rule="between", lower=98.0, upper=102.0):
        return {"Item": name, "Result": result, "Unit": "%", "Rule": rule,
                "Lower": lower, "Upper": upper, "Note": "Synthetic summary-gate fixture only"}

    columns = ["Item", "Result", "Unit", "Rule", "Lower", "Upper", "Note"]
    fixtures = {
        "assay": pd.DataFrame([row("Missing numeric result", None), row("Informational result", 99, "info")]),
        "related_substances": pd.DataFrame([row("Numeric pass", 99), row("Missing second result", None)]),
        "dissolution": pd.DataFrame([row("Numeric pass", 99)]),
        "elemental_impurities": pd.DataFrame([row("Numeric review", 90), row("Informational result", None, "info")]),
        "nitrosamines": pd.DataFrame(columns=columns),
    }
    page.session_state["validation_ext_tables"] = fixtures
    page.button(key="workflow_response").click().run(timeout=30)
    assert_no_exception(page)
    packet = next(widget.value for widget in page.text_area if len(str(widget.value)) > 500)
    expected = {"assay": "Info", "related_substances": "Info", "dissolution": "Pass",
                "elemental_impurities": "Review", "nitrosamines": "Info"}
    for profile in PROFILES:
        label = profile["en"]
        gates = [line.split("|")[2].strip() for line in packet.splitlines()
                 if line.startswith("| " + label + " |") and len(line.split("|")) > 6
                 and line.split("|")[2].strip() in {"Pass", "Review", "Info"}]
        if not gates or set(gates) != {expected[profile["key"]]}:
            raise AssertionError(f"Incomplete/partial results or active-table memo mismatch: {label}: {gates}")


def main() -> None:
    assert_localization_schema_and_extension_idempotency()
    test = assert_landing_and_entry()
    assert_public_dmf_lists()
    with patch.dict("os.environ", {"VCC_MFDS_SERVICE_KEY": ""}), patch("fda_reference_ui._live_rxnorm", return_value=()):
        assert_live_reference_lookup()
        with patch("fda_reference_ui._live_fda", return_value=()):
            assert_workspace_ingredient_lookup()
            assert_public_reference_search()
            assert_product_reference_scope()
    assert_navigation_and_session_persistence(test)
    assert_calculation_inputs_survive_navigation()
    assert_edited_validation_criteria_and_q14_survive_navigation()
    assert_validation_summary_requires_complete_numeric_results()
    assert_q3d_scope_and_pde_edits_survive_navigation()
    assert_related_pde_calculation_and_application_survive_navigation()

    page_checks = {
        "intake": ["고객 CTD 문서 접수", "문서 접수", "고객 질문", "CTD 업데이트"],
        "documents": ["원문·확인값 입력", "문서 적용 로직", "핵심 판단 포인트", "문서 입력값을 근거 맵에 적용", "DMF 원문 입력", "CTD 3.2.S 원료의약품 입력", "CTD 3.2.P 완제의약품 입력"],
        "dashboard": ["문서 접수 준비도", "CTD 문서 준비도", "판단 배경", "핵심 판단 포인트"],
        "evidence": ["CTD 근거 맵", "제품 프로필 기반 검토 질문", "고위험 CTD 항목"],
        "spec": ["규격 설정 근거 (P.5.6)", "심사 리스크 집중 검토"],
        "dmf": ["원료·완제 연결성"],
        "validation": ["계산·밸리데이션 검토", "시험항목별 밸리데이션 선택"],
        "response": ["검토 메모", "검토 메모 미리보기", "Markdown 미리보기", "API 패키지가 완제 조성"],
        "launcher": ["연결 도구", "Clinical Trial Intelligence", "ToxiGuard-SOP Gate", "ToxiGuard-MediLens"],
    }
    for page_key, expected in page_checks.items():
        run_page(page_key, expected)
    assert_body_translation()

    validation_page = AppTest.from_file(str(APP))
    validation_page.session_state["entered_app"] = True
    validation_page.session_state["validation_test_item"] = "elemental_impurities"
    validation_page.query_params["page"] = "validation"
    validation_page.query_params["lang"] = "ko"
    validation_page.run(timeout=30)
    if validation_page.exception:
        raise AssertionError(validation_page.exception)
    validation_text = collect_visible_text(validation_page)
    if validation_page.selectbox(key="detail_page_widget").value != "validation":
        raise AssertionError("The validation URL did not synchronize the native page selector")
    expected_validation_items = [
        "함량",
        "유연물질",
        "용출",
        "금속불순물",
        "니트로사민",
        "ICH M14",
        "ICH Q14 분석법 설정 문제점",
        "ICH Q14는 최소·강화 접근법을 허용합니다",
        "ICH Q3D 금속불순물 범위",
        "Q3D 실무 해석",
        "Full Q3D screening",
        "투여경로",
        "허용농도",
    ]
    missing_validation_items = [label for label in expected_validation_items if label not in validation_text]
    if missing_validation_items:
        raise AssertionError(f"Missing test-specific validation review items: {missing_validation_items}")

    related_page = AppTest.from_file(str(APP))
    related_page.session_state["entered_app"] = True
    related_page.session_state["validation_test_item"] = "related_substances"
    related_page.query_params["page"] = "validation"
    related_page.query_params["lang"] = "ko"
    related_page.run(timeout=30)
    if related_page.exception:
        raise AssertionError(related_page.exception)
    related_text = collect_visible_text(related_page)
    expected_related_items = [
        "유연물질 PDE/TDI 기준량",
        "ICH Q3B(R2)",
        "검토 대상과 적용 범위",
        "안전성 입증",
    ]
    missing_related_items = [label for label in expected_related_items if label not in related_text]
    if missing_related_items:
        raise AssertionError(f"Missing related-substance PDE review items: {missing_related_items}")

    print("ToxiGuard Platform Ver.3 validation passed")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
