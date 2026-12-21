"""Public analytical-method and specification comparison."""

from collections import Counter, defaultdict
from collections.abc import Callable
from base64 import b64encode
from dataclasses import dataclass
from difflib import get_close_matches
from functools import lru_cache
from html import escape
from os import getenv
from pathlib import Path
from unicodedata import normalize
from urllib.parse import urlsplit

import streamlit as st

from dmf_reference_ui import render_dmf_import, render_dmf_results
from fda_product_import import MAX_UPLOAD_BYTES, parse_fda_products
from fda_reference_catalog import (
    STARTER_CATALOG, MethodReference, ProductReference, ReferenceSource, related_compendial_references,
    related_ingredient_references, search_ingredients, search_references,
)
from method_reference_defaults import SUPPLEMENTS

from mfds_reference import MfdsLookupError, search_mfds_products
from reference_source_import import (
    EMA_DATA_URL, load_ema_catalog, load_fda_archive, load_fda_catalog, parse_ema_catalog,
    search_fda_archive, search_fda_products,
)
from rxnorm_reference import search_rxnorm_ingredients


RESULT_LIMIT = 30
JURISDICTIONS = ("KR", "US", "EU")
WORKFLOW_ART = Path(__file__).resolve().parent / "assets" / "workflow"
COVERAGE = {
    "both": ("방법 요약·기준 수록", "Method summary and criterion included", "기준·방법", "Both"),
    "criterion": ("기준만 수록", "Criterion only", "기준", "Criterion"),
    "method": ("방법 요약만 수록", "Method summary only", "방법", "Method"),
    "mentioned": ("시험 항목만 수록", "Test mentioned only", "항목만", "Test only"),
    "unknown": ("시험 근거 미확인", "Test evidence unconfirmed", "미확인", "Unconfirmed"),
}
FDA_DATA_URL = "https://www.fda.gov/drugs/drug-approvals-and-databases/drugsfda-data-files"
FDA_SEARCH_URL = "https://www.accessdata.fda.gov/scripts/cder/daf/"
FDA_DISSOLUTION_URL = "https://www.accessdata.fda.gov/scripts/cder/dissolution/"

STYLE = """
<style>
.block-container {padding-top:3rem!important}
.vcc-workspace-header {padding:6px 14px!important;margin-bottom:4px!important}
.vcc-workspace-companion .vcc-nora__stage {width:42px!important}
.vcc-workspace-companion .vcc-nora__caption {display:none}
.st-key-reference_heading h1 {
  font-size: clamp(1.4rem, 2.3vw, 1.7rem); line-height: 1.15; padding:0;margin:0;
}
:is(.st-key-reference_search_controls, .st-key-reference_review_search_controls) [data-testid="stHorizontalBlock"] {
  display: grid; grid-template-columns: minmax(0, 4fr) minmax(110px, 1fr); align-items: end; gap: 8px;
}
:is(.st-key-reference_search_controls, .st-key-reference_review_search_controls) [data-testid="stColumn"] {
  width: 100% !important; min-width: 0 !important;
}
.ref-overview { color: #183642; overflow-wrap: anywhere; }
.ref-overview h4 { padding: 0; margin: 0; line-height: 1.35; font-size: 1rem; }
.ref-test-detail { border: 1px solid #dbe8e6; border-left: 3px solid #87b4aa;
  border-radius: 8px; margin-top: 8px; background: #fbfdfc; color: #183642; overflow-wrap: anywhere; }
.ref-test-detail summary { cursor: pointer; padding: 10px 12px; }
.ref-test-detail summary:focus-visible { outline: 2px solid #267a73; outline-offset: 2px; }
.ref-test-detail > .ref-grid { padding: 0 10px 10px; }
.ref-test-limit { display: block; margin-top: 4px; color: #315d65; font-size: .85rem; }
.ref-test-limit strong { color: #155c51; }
.ref-detail-action { margin-inline-start: 8px; color: #315d65; font-size: .78rem; }
.ref-coverage { display: inline-block; border-radius: 6px; padding: 2px 6px; color: #375764;
  background: #edf3f5; font-size: .76rem; }
.ref-status-both { --ref-ink: #176154; --ref-tint: #dcf0e9; --ref-mark: #258678; }
.ref-status-criterion { --ref-ink: #29547e; --ref-tint: #e6f0fc; --ref-mark: #477fb1; }
.ref-status-method { --ref-ink: #584579; --ref-tint: #f1ebfa; --ref-mark: #8769ac; }
.ref-status-mentioned { --ref-ink: #705322; --ref-tint: #f8efdd; --ref-mark: #a77c37; }
.ref-status-unknown { --ref-ink: #526469; --ref-tint: #eff3f3; --ref-mark: #798d92; }
.ref-coverage, .ref-matrix-status { color: var(--ref-ink); background: var(--ref-tint); }
.ref-coverage::before, .ref-matrix-status::before {
  content: ""; display: inline-block; width: .49em; height: .49em; margin-right: .36em;
  vertical-align: .13em; border-radius: 50%; background: var(--ref-mark);
}
.ref-status-criterion::before { border-radius: 1px; }
.ref-status-method::before { border-radius: 1px; transform: rotate(45deg); }
.ref-status-mentioned::before { background: transparent; border: 1px solid var(--ref-mark); }
.ref-status-unknown::before { height: 1px; vertical-align: .25em; }
.ref-grid { display: grid; grid-template-columns: repeat(var(--ref-count), minmax(0, 1fr)); gap: 12px; }
.ref-card {
  background: #fff; border: 1px solid #d5e4e3; border-top: 3px solid #267a73;
  border-radius: 12px; padding: 14px 16px; color: #183642; overflow-wrap: anywhere;
}
.ref-identity { background: linear-gradient(145deg, #eaf6f2, #fff 66%); }
.ref-identity h3 { font-size: 1.14rem; line-height: 1.3; padding: 0; margin: 5px 0; }
.ref-identity p { margin: 4px 0 0; color: #415e67; font-size: .9rem; }
.ref-kicker { display: block; color: #225b59; font-size: .76rem; font-weight: 750; }
.ref-card dl { padding: 0; margin: 8px 0; }
.ref-card dt { color: #315d65; font-weight: 750; font-size: .82rem; }
.ref-card dd { padding: 0; margin: 2px 0 9px; font-size: .91rem; line-height: 1.5; }
.ref-card dd:last-child { margin-bottom: 0; }
.ref-card .ref-unknown { color: #735320; }
.ref-source { display: block; margin-top: 8px; font-size: .8rem; line-height: 1.4; }
.ref-source a { color: #145f62; text-underline-offset: .15em; }
.ref-scope { display: inline-block; color: #255f59; background: #e8f3ef; border-radius: 6px; padding: 2px 6px; margin: 4px 0; font-size: .76rem; }
.ref-card .ref-item { font-weight: 700; font-size: .82rem; color: #345961; }
.ref-card .ref-method + .ref-method { border-top: 1px solid #e2eceb; margin-top: 12px; padding-top: 8px; }
.ref-criteria-summary {
  background: #f0f8f5; border: 1px solid #c9e4dc; border-radius: 14px;
  color: #183642; padding: clamp(12px, 2.4vw, 20px); overflow-wrap: anywhere;
}
.ref-section-title { display: flex; gap: 9px; align-items: center; }
.ref-section-title img { width: 34px; height: 34px; flex: 0 0 auto; }
.ref-section-title h2 { margin: 0; padding: 0; font-size: 1.22rem; }
.ref-criteria-note { color: #3e6067; font-size: .85rem; margin: 4px 0 14px; }
.ref-criteria-group + .ref-criteria-group { margin-top: 12px; }
.ref-criteria-summary h3 { color: #315d65; margin: 0 0 6px; padding: 0; font-size: .88rem; }
.ref-criteria-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); gap: 8px; align-items: start; }
.ref-criteria-country { background: #fff; border: 1px solid #d5e4e3; border-radius: 10px; padding: 10px 12px; }
.ref-criteria-summary h4 { margin: 0; padding: 0; font-size: .96rem; }
.ref-criteria-entry { margin-top: 8px; padding-top: 8px; border-top: 1px solid #e2eceb; }
.ref-criteria-test + .ref-criteria-test { margin-top: 5px; }
.ref-criteria-label, .ref-criteria-applies { display: block; color: #3e6067; font-size: .8rem; }
.ref-criteria-value { display: block; color: #155c51; font-weight: 750; margin: 1px 0 2px; }
.ref-criteria-applies { margin-top: 5px; }
.ref-criteria-entry .ref-source { margin-top: 1px; }
.ref-criteria-missing { margin: 6px 0 0; color: #526469; font-size: .84rem; }
.ref-test-matrix {
  padding: clamp(12px, 2.4vw, 20px); background: #fff; color: #183642;
  border: 1px solid #d5e4e3; border-radius: 14px; overflow-wrap: anywhere;
}
.ref-test-matrix .ref-criteria-note { margin-bottom: 8px; }
[data-testid="stHtml"] .ref-test-matrix table {
  width: 100%; table-layout: fixed; border-collapse: collapse; border: 0; margin: 0 0 12px;
}
.ref-test-matrix caption { text-align: left; padding: 2px 0 5px; color: #315d65; font-weight: 750; }
[data-testid="stHtml"] .ref-test-matrix :is(th, td) {
  border: 0; border-bottom: 1px solid #e2eceb; text-align: left; padding: 6px;
  font-size: .85rem; line-height: 1.45;
}
.ref-test-matrix thead { background: #eef5f4; }
.ref-test-matrix thead th:first-child { width: 28%; }
.ref-test-matrix tbody tr:nth-child(even) { background: #f8fbfa; }
.ref-matrix-status { display: inline-block; padding: 2px 5px; border-radius: 5px; font-size: .76rem; }
.ref-matrix-status + .ref-matrix-status { margin: 3px 0 0 3px; }
@media (prefers-reduced-motion: no-preference) {
  .ref-criteria-summary, .ref-test-matrix, .ref-overview { animation: ref-result-in 280ms ease-out both; }
  .ref-test-matrix tbody tr { animation: ref-result-in 250ms ease-out both; }
  .ref-test-matrix tbody tr:nth-child(2) { animation-delay: 35ms; }
  .ref-test-matrix tbody tr:nth-child(3) { animation-delay: 70ms; }
  .ref-test-matrix tbody tr:nth-child(n+4) { animation-delay: 100ms; }
}
@keyframes ref-result-in {
  from { opacity: .72; transform: translateY(4px); }
  to { opacity: 1; transform: translateY(0); }
}
@media (max-width: 620px) {
  :is(.st-key-reference_search_controls, .st-key-reference_review_search_controls) [data-testid="stHorizontalBlock"] {
    grid-template-columns: 1fr;
  }
  .ref-grid { grid-template-columns: 1fr; gap: 8px; }
  [data-testid="stHtml"] .ref-test-matrix :is(th, td) { padding: 4px 3px; font-size: .75rem; }
  .ref-matrix-status { padding: 2px 3px; font-size: .7rem; }
}
.st-key-reference_overview [data-testid="stVerticalBlockBorderWrapper"] { border-color: #d5e4e3; }
</style>
"""


def _title(record: ProductReference, lang: str) -> str:
    return " · ".join(part for part in (record.name.text(lang), record.strength) if part)


def _region(jurisdiction: str, lang: str) -> str:
    jurisdictions = {"KR": ("대한민국", "Korea"), "US": ("미국", "United States"), "EU": ("유럽연합", "European Union"), "WHO": ("WHO 국제약전", "WHO International Pharmacopoeia")}
    return jurisdictions.get(jurisdiction, (jurisdiction, jurisdiction))[0 if lang == "ko" else 1]


def _kind_label(kind: str, lang: str) -> str:
    kinds = {"api": ("원료", "Drug substance"), "product": ("완제", "Drug product")}
    return kinds[kind][0 if lang == "ko" else 1]


def _scope(record: ProductReference, lang: str) -> str:
    return " · ".join((_region(record.jurisdiction, lang), _kind_label(record.kind, lang)))


def _source_html(source: ReferenceSource, lang: str, *, compact: bool = False) -> str:
    parts = [source.title.text(lang), source.identifier, source.version]
    if source.locator is not None:
        parts.append(source.locator.text(lang))
    label = escape(" · ".join(part for part in parts if part))
    parsed = urlsplit(source.url)
    if parsed.scheme == "https" and parsed.hostname and parsed.username is None and parsed.password is None:
        text = ("원문 보기" if lang == "ko" else "View source") if compact else label
        details = f' title="{label}" aria-label="{text} · {label}"' if compact else ""
        label = f'<a href="{escape(source.url, quote=True)}" rel="noopener noreferrer" target="_blank"{details}>{text} ↗</a>'
    return f'<small class="ref-source">{label}</small>'


@lru_cache(maxsize=2)
def _heading_art(name: str) -> str:
    asset = WORKFLOW_ART / f"{name}.png"
    if not asset.is_file():
        return ""
    data = b64encode(asset.read_bytes()).decode("ascii")
    return f'<img src="data:image/png;base64,{data}" alt="" width="34" height="34">'


def _criteria_record_html(record: ProductReference, lang: str) -> str:
    sources: dict[ReferenceSource, list[str]] = defaultdict(list)
    for method in record.methods:
        if method.criterion is not None:
            sources[method.source].append(
                '<div class="ref-criteria-test">'
                f'<span class="ref-criteria-label">{escape(method.test.text(lang))}</span>'
                f'<strong class="ref-criteria-value">{escape(method.criterion.text(lang))}</strong></div>'
            )
    title = escape(_title(record, lang))
    return "".join(
        f'<div class="ref-criteria-entry">{"".join(tests)}'
        f'<small class="ref-criteria-applies">{title}</small>{_source_html(source, lang, compact=True)}</div>'
        for source, tests in sources.items()
    )


def _render_criteria_summary(
    records: list[ProductReference], lang: str, *, related: bool = False,
) -> None:
    ko = lang == "ko"
    if related:
        heading = "관련 원료 허용기준" if ko else "Related drug substance criteria"
        note = "원료에 적용되는 허용기준입니다." if ko else "These criteria apply to the drug substance."
        title_id = "reference-related-criteria"
    else:
        heading = "국가·지역별 허용기준" if ko else "Acceptance criteria by country or region"
        note = ("허용기준은 국가·지역과 적용 범위에 따라 다를 수 있습니다." if ko
                else "Acceptance criteria can vary by country or region and what they apply to.")
        title_id = "reference-criteria"
    missing = "공개 자료에서 미확인" if ko else "Unconfirmed in public sources"
    by_kind: dict[str, dict[str, list[ProductReference]]] = defaultdict(lambda: defaultdict(list))
    for record in records:
        by_kind[record.kind][record.jurisdiction].append(record)
    groups = []
    for kind in ("api", "product"):
        regions = by_kind.get(kind)
        if not regions:
            continue
        countries = []
        for jurisdiction in (*JURISDICTIONS, *(code for code in regions if code not in JURISDICTIONS)):
            country_records = regions.get(jurisdiction)
            if not country_records:
                continue
            entries = "".join(_criteria_record_html(record, lang) for record in country_records)
            detail = entries or f'<p class="ref-criteria-missing">{missing}</p>'
            countries.append(
                f'<article class="ref-criteria-country"><h4>{escape(_region(jurisdiction, lang))}</h4>'
                f'{detail}</article>'
            )
        groups.append(
            f'<div class="ref-criteria-group"><h3>{escape(_kind_label(kind, lang))}</h3>'
            f'<div class="ref-criteria-grid">{"".join(countries)}</div></div>'
        )
    st.html(
        f'<section class="ref-criteria-summary" aria-labelledby="{title_id}">'
        f'<div class="ref-section-title">{_heading_art("validation")}<h2 id="{title_id}">{heading}</h2></div>'
        f'<p class="ref-criteria-note">{note}</p>{"".join(groups)}</section>'
    )


def _render_test_matrix(
    records: list[ProductReference], lang: str, *, related: bool = False,
) -> None:
    ko = lang == "ko"
    tests_by_kind: dict[str, dict[str, str]] = defaultdict(dict)
    states: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for record in records:
        for reference in record.methods:
            test = reference.test.en
            tests_by_kind[record.kind][test] = reference.test.text(lang)
            states[record.kind, test, record.jurisdiction].add(_coverage_state(reference))
    if not tests_by_kind:
        return

    columns = ("한국", "미국", "EU") if ko else ("Korea", "US", "EU")
    regions = "".join(
        f'<th scope="col" data-region="{region}" aria-label="{_region(region, lang)}">{label}</th>'
        for region, label in zip(JURISDICTIONS, columns)
    )
    test_label = "시험 항목" if ko else "Test"
    tables = []
    for kind in ("api", "product"):
        tests = tests_by_kind.get(kind)
        if not tests:
            continue
        rows = []
        for test, label in tests.items():
            cells = []
            for region in JURISDICTIONS:
                cell_states = states.get((kind, test, region), {"unknown"})
                markers = "".join(_coverage_badge(state, lang, compact=True) for state in COVERAGE if state in cell_states)
                cells.append(f"<td>{markers}</td>")
            rows.append(f'<tr><th scope="row">{escape(label)}</th>{"".join(cells)}</tr>')
        tables.append(
            f'<table data-kind="{kind}"><caption>{escape(_kind_label(kind, lang))}</caption>'
            f'<thead><tr><th scope="col">{test_label}</th>{regions}</tr></thead><tbody>{"".join(rows)}</tbody></table>'
        )
    if related:
        heading = "관련 원료 시험 항목 비교" if ko else "Related drug substance tests"
        title_id = "reference-related-test-matrix"
    else:
        heading = "시험 항목 비교" if ko else "Test coverage by country or region"
        title_id = "reference-test-matrix"
    note = ("공개 자료에 수록된 기준·시험방법을 표시합니다. 아래에서 시험 항목을 클릭하면 시험방법과 출처가 펼쳐집니다." if ko
            else "See which criteria or methods the public sources include. Open a test below to see its method and sources.")
    st.html(
        f'<section class="ref-test-matrix" aria-labelledby="{title_id}">'
        f'<div class="ref-section-title">{_heading_art("method")}<h2 id="{title_id}">{heading}</h2></div>'
        f'<p class="ref-criteria-note">{note}</p>{"".join(tables)}</section>'
    )


def _identity_html(record: ProductReference, lang: str) -> str:
    details = [", ".join(item.text(lang) for item in record.ingredients), record.dosage_form.text(lang)]
    if record.route is not None:
        details.append(record.route.text(lang))
    if record.identifier:
        details.append(record.identifier)
    if record.product_number:
        label = "품목번호" if lang == "ko" else "Product no."
        details.append(f"{label} {record.product_number}")
    if record.marketing_status:
        details.extend(status.text(lang) for status in record.marketing_status)
    applicability = f'<p>{escape(record.applicability.text(lang))}</p>' if record.applicability is not None else ""
    return (
        '<article class="ref-card ref-identity">'
        f'<span class="ref-kicker">{escape(_scope(record, lang))}</span><h3>{escape(_title(record, lang))}</h3>'
        f'<p>{escape(" · ".join(item for item in details if item))}</p>{applicability}'
        f'{_source_html(record.identity_source, lang)}</article>'
    )


def _coverage_state(reference: MethodReference | None) -> str:
    if reference is None:
        return "unknown"
    if reference.method is not None:
        return "both" if reference.criterion is not None else "method"
    return "criterion" if reference.criterion is not None else "mentioned"


def _coverage_badge(state: str, lang: str, *, compact: bool = False) -> str:
    index = 0 if lang == "ko" else 1
    label = COVERAGE[state][index]
    if compact:
        text = COVERAGE[state][index + 2]
        return f'<span class="ref-matrix-status ref-status-{state}" title="{label}">{text}</span>'
    return f'<span class="ref-coverage ref-status-{state}">{label}</span>'


def _method_html(references: list[MethodReference], record: ProductReference, lang: str) -> str:
    ko = lang == "ko"
    unknown = "이 출처에서 미확인" if ko else "Unconfirmed in this source"
    fields = ("허용기준", "시험방법 요약") if ko else ("Acceptance criterion", "Test method summary")
    states = references or [None]
    methods = []
    for reference in states:
        method = reference.method if reference is not None else None
        criteria = reference.criterion if reference is not None else None
        scope = f'<span class="ref-scope">{escape(reference.scope.text(lang))}</span>' if reference is not None else ""
        source = _source_html(reference.source, lang) if reference is not None else ""
        values = "".join(
            f'<dt>{field}</dt><dd>{escape(value.text(lang))}</dd>' if value is not None
            else f'<dt>{field}</dt><dd class="ref-unknown">{escape(unknown)}</dd>'
            for field, value in zip(fields, (criteria, method))
        )
        badge = _coverage_badge(_coverage_state(reference), lang)
        methods.append(f'<div class="ref-method">{badge} {scope}<dl>{values}</dl>{source}</div>')
    return (
        '<article class="ref-card">'
        f'<span class="ref-item">{escape(_title(record, lang))} · {escape(_scope(record, lang))}</span>'
        + "".join(methods) + "</article>"
    )


def _test_disclosure(
    label: str, entries: list[tuple[ProductReference, list[MethodReference]]], lang: str,
) -> str:
    ko = lang == "ko"
    unknown = "공개 자료에서 미확인" if ko else "Unconfirmed in public sources"
    action = "시험방법 상세" if ko else "Method details"
    summaries = []
    cards = []
    for record, methods in entries:
        criteria = dict.fromkeys(ref.criterion.text(lang) for ref in methods if ref.criterion is not None)
        value = " / ".join(criteria) if criteria else unknown
        scope = f"{_region(record.jurisdiction, lang)} · {_title(record, lang)}" if len(entries) > 1 else _region(record.jurisdiction, lang)
        summaries.append(
            f'<span class="ref-test-limit"><span>{escape(scope)}</span> <strong>{escape(value)}</strong></span>'
        )
        cards.append(_method_html(methods, record, lang))
    return (
        '<details class="ref-test-detail"><summary>'
        f'<strong>{escape(label)}</strong><span class="ref-detail-action">{action}</span>{"".join(summaries)}'
        f'</summary><div class="ref-grid" style="--ref-count:{len(entries)}">{"".join(cards)}</div></details>'
    )


def _render_comparison(records: list[ProductReference], lang: str) -> None:
    ko = lang == "ko"
    _render_criteria_summary(records, lang)
    _render_test_matrix(records, lang)
    columns = len(records)
    grid = f'<div class="ref-grid" style="--ref-count:{columns}">'
    st.html(grid + "".join(_identity_html(record, lang) for record in records) + "</div>")
    if len(records) == 2 and (records[0].jurisdiction, records[0].kind) != (records[1].jurisdiction, records[1].kind):
        st.caption("관할 또는 원료·완제 범위가 다릅니다. 각 출처의 적용 범위와 기준 단위를 함께 확인하세요."
                   if ko else "These sources cover different jurisdictions or material types. Check the scope and basis of each criterion.")
    tests = {}
    coverage: Counter[str] = Counter()
    for record in records:
        record_tests = {reference.test.en: reference.test.text(lang) for reference in record.methods}
        tests.update(record_tests)
        coverage.update(record_tests.keys())
    if not tests:
        tests[""] = "기시법·기준 확인 상태" if ko else "Method and criterion coverage"
    for test in sorted(tests, key=lambda key: -coverage[key]):
        references = [(record, [ref for ref in record.methods if ref.test.en == test]) for record in records]
        st.html(_test_disclosure(tests[test], references, lang))


def _set_query(prefix: str, query: str) -> None:
    query = query.strip()
    st.session_state[f"{prefix}_query"] = query
    st.session_state[f"{prefix}_query_input"] = query
    st.session_state[f"{prefix}_bound_query"] = query


def _open_review(go_to_page: Callable[[str], None], record_key: str | None = None) -> None:
    query = st.session_state.get("reference_query", "")
    if record_key is not None or query != st.session_state.get("reference_review_query"):
        _set_query("reference_review", query)
        st.session_state.reference_choices = [record_key] if record_key else []
        st.session_state.reference_kept_selection = record_key is not None
        st.session_state.reference_last_review_query = query if record_key else None
    go_to_page("reference_review")


def _overview_entry(
    record: ProductReference,
    methods: tuple[MethodReference, ...],
    lang: str,
    go_to_page: Callable[[str], None],
) -> None:
    ko = lang == "ko"
    unknown = "공개 자료에서 미확인" if ko else "Unconfirmed in public sources"
    with st.container(border=True):
        contents, action = st.columns([4, 1], vertical_alignment="center")
        tests = defaultdict(list)
        for method in methods:
            tests[method.test.en].append(method)
        rows = [
            _test_disclosure(group[0].test.text(lang), [(record, group)], lang)
            for group in tests.values()
        ]
        if not rows:
            detail = ("제품 식별은 확인 · 해당 품목의 승인 기시법·기준은 이 출처에서 미확인" if ko else
                      "Product identity located · the product's approved procedure and criteria are unconfirmed in this source") if record.kind == "product" else unknown
            rows.append(f'<p class="ref-criteria-missing">{unknown}</p><p>{escape(detail)}</p>{_source_html(record.identity_source, lang)}')
        contents.html(
            '<article class="ref-overview">'
            f'<span class="ref-kicker">{escape(_kind_label(record.kind, lang))}</span><h4>{escape(_title(record, lang))}</h4>'
            f'{"".join(rows)}</article>'
        )
        action.button(
            "기시법 검토" if ko else "Review methods", icon=":material/arrow_forward:",
            key=f"reference_open_{record.key}", width="stretch", on_click=_open_review, args=(go_to_page, record.key),
        )


def _render_region_list(
    regions: dict[str, list[ProductReference]], lang: str, go_to_page: Callable[[str], None],
) -> None:
    ko = lang == "ko"
    for jurisdiction in sorted(regions, key=lambda code: (JURISDICTIONS.index(code) if code in JURISDICTIONS else len(JURISDICTIONS), code)):
        st.subheader(_region(jurisdiction, lang))
        covered = []
        remaining = []
        for record in regions[jurisdiction]:
            methods = record.methods
            if methods:
                covered.append((record, methods))
            else:
                remaining.append(record)
        for record, methods in covered:
            _overview_entry(record, methods, lang, go_to_page)
        if not covered and remaining:
            _overview_entry(remaining[0], (), lang, go_to_page)
            remaining = remaining[1:]
        if remaining:
            label = (f"시험 근거 미확인 자료 ({len(remaining)})" if ko
                     else f"References without confirmed test evidence ({len(remaining)})")
            with st.expander(label):
                for record in remaining:
                    _overview_entry(record, (), lang, go_to_page)


def _open_compendial_review(record: ProductReference, lang: str, go_to_page) -> None:
    from method_reference_ui import start_reference
    start_reference(record, lang)
    go_to_page("method")


def _render_product_method_bridge(matches, compendial, lang, go_to_page, *, prefix):
    """Connect brand identities to separate monographs without assigning them."""
    if not compendial:
        return
    products = [record for record in matches if record.kind == "product" and record.reference_type != "compendial"]
    if not products:
        return
    ko = lang == "ko"
    st.markdown("### 제품명 → 성분 → 기시법 근거" if ko else "### Product → ingredient → analytical references")
    st.caption("브랜드명만으로 함량·제형을 확정하지 않습니다. 아래는 검색된 제품 후보이며, 서방정·어린이용·복합제 전체 목록은 아닙니다."
               if ko else "A brand alone does not establish strength or form. These are matching candidates, not a complete list of extended-release, children's or combination products.")
    by_key = {record.key: record for record in products}
    selected = st.selectbox("확인할 완제품 · 함량·제형·국가 선택" if ko else "Select the product, strength, form and market",
                            list(by_key), index=None, placeholder="제품 후보를 선택하세요" if ko else "Choose a product candidate",
                            format_func=lambda key: f"{_title(by_key[key], lang)} · {by_key[key].dosage_form.text(lang)} · {_region(by_key[key].jurisdiction, lang)}",
                            key=prefix + "_linked_product")
    if selected is not None:
        record = by_key[selected]
        st.write(("연결 성분 · " if ko else "Linked ingredient · ") + " / ".join(item.text(lang) for item in record.ingredients))
        st.link_button("선택한 제품의 식별 원문" if ko else "Selected product identity source", record.identity_source.url)
        compendial = related_compendial_references((record,), compendial)
        if not compendial:
            st.info("선택한 제품의 제형·성분에 연결할 일반 각조가 없습니다. 해당 제품의 승인 기시법과 적용 각조를 확인하세요."
                    if ko else "No general monograph matches the selected product's form and ingredients. Check its approved procedure and applicable monograph.")
            return
    else:
        st.caption("아래 각조는 검색된 일반 정제 후보의 참고자료입니다. 제품을 선택하면 해당 제형·성분에 맞는 연결만 표시합니다."
                   if ko else "The monographs below are references for matching conventional-tablet candidates. Selecting a product restricts them to its form and ingredients.")
    st.info("제품 식별 근거와 약전 참고 기준을 연결했습니다. 해당 브랜드의 승인 기시법·출하규격은 별도 확인 대상입니다."
            if ko else "Product identities are connected to compendial references. The brand's approved procedure and release specification still require separate confirmation.")
    for record in compendial:
        for method in record.methods:
            criterion = method.criterion.text(lang) if method.criterion else ("기준 미확인" if ko else "Criterion unconfirmed")
            st.html('<div class="ref-method"><strong>' + escape(record.name.text(lang)) + '</strong><p>' + escape(criterion) + '</p><p>'
                    + (("완제 시험방법·조건 근거" if ko else "Finished-product procedure / condition reference") if method.method else
                       ("완제 일반 각조의 공개 정의 · 상세 시험방법은 공개 미리보기에서 미확인" if ko else "General tablet monograph public definition · detailed procedure unavailable in the preview"))
                    + '</p>' + _source_html(method.source, lang) + '</div>')
        if go_to_page is not None:
            st.button("이 약전 기준으로 새 검토" if ko else "Start a separate monograph review", key=prefix + "_start_" + record.key,
                      icon=":material/science:", on_click=_open_compendial_review, args=(record, lang, go_to_page))
    st.caption("원료의 건조물 함량 기준과 완제의 표시량 기준은 구분합니다. 참고값을 타이레놀 승인규격으로 자동 적용하지 않습니다."
               if ko else "Drug-substance dried-basis content and tablet label-claim content stay separate. Reference values are not applied as a Tylenol approved specification.")


def _render_country_overview(
    catalog: tuple[ProductReference, ...], lang: str, go_to_page: Callable[[str], None],
) -> None:
    ko = lang == "ko"
    query = st.session_state.get("reference_query", "")
    if not query:
        return
    catalog = _catalog_for_query(query, catalog, lang, widget_prefix="reference")
    from method_reference_ui import render_lookup
    render_lookup(query, catalog, lang, go_to_page, prefix="reference_lookup")
    with st.expander("국가별 자료 · 상세 근거" if ko else "Country references and full evidence", expanded=False):
        matches = search_references(query, catalog)
        if not matches:
            render_dmf_results(query, (), lang)
            st.info("현재 공개 자료 모음에 일치하는 자료가 없습니다. 성분 영문명이나 제품명으로도 검색해 보세요."
                    if ko else "No matches in the current public reference collection. Try the ingredient in English or search by product name.")
            return
        related = related_ingredient_references(query, matches, catalog)
        compendial = related_compendial_references(matches, catalog)
        _render_product_method_bridge(matches, compendial, lang, go_to_page, prefix="reference")
        regions = defaultdict(list)
        # Preserve at least one listing for every represented country or region
        # when a large imported US catalog matches the same query.
        for record in sorted(matches, key=lambda record: not record.methods):
            if len(regions[record.jurisdiction]) < RESULT_LIMIT:
                regions[record.jurisdiction].append(record)
        visible_matches = [record for country_records in regions.values() for record in country_records]
        _render_criteria_summary(visible_matches, lang)
        if related:
            _render_criteria_summary(list(related), lang, related=True)
        aliases = {
            item.en for record in (*matches, *related) for item in record.ingredients
            if query.casefold() in {item.ko.casefold(), item.en.casefold(), record.name.ko.casefold(), record.name.en.casefold()}
            or record in related
        }
        render_dmf_results(query, aliases, lang)
        _render_test_matrix(visible_matches, lang)
        if related:
            _render_test_matrix(list(related), lang, related=True)
        if sum(len(records) for records in regions.values()) < len(matches):
            st.caption("국가·지역별 상위 30건을 표시합니다. 성분명과 함께 함량이나 제형을 입력해 범위를 좁힐 수 있습니다."
                       if ko else "Showing up to 30 entries per country or region. Add strength or dosage form to narrow the results.")
        with st.container(key="reference_overview"):
            _render_region_list(regions, lang, go_to_page)
        if related:
            with st.container(key="reference_related_ingredients"):
                st.divider()
                st.header("관련 원료 근거" if ko else "Related drug substance references")
                st.caption("아래 시험방법과 기준의 적용 범위는 원료입니다. 완제의 출하·유효기간 규격은 해당 품목 원문에서 확인하세요."
                           if ko else "These references apply to the drug substance. Confirm finished product release and shelf-life criteria in the product's approved source.")
                raw_regions = defaultdict(list)
                for record in related:
                    raw_regions[record.jurisdiction].append(record)
                _render_region_list(raw_regions, lang, go_to_page)


def _remember_comparison() -> None:
    st.session_state.reference_choices = list(st.session_state.reference_comparison)
    st.session_state.reference_kept_selection = bool(st.session_state.reference_choices)


def _render_review_results(catalog: tuple[ProductReference, ...], lang: str, go_to_page=None) -> None:
    ko = lang == "ko"
    query = st.session_state.get("reference_review_query", "")
    if not query:
        return

    catalog = _catalog_for_query(query, catalog, lang, widget_prefix="reference_review")
    from method_reference_ui import render_lookup
    lookup = render_lookup(query, catalog, lang, go_to_page, prefix="reference_review_lookup")
    matches = search_references(query, catalog)
    related = related_ingredient_references(query, matches, catalog)
    compendial = related_compendial_references(matches, catalog)
    shown = matches[:RESULT_LIMIT]
    choices = st.session_state.get("reference_choices", [])
    shown_by_key = {record.key: record for record in (*shown, *related, *compendial, *lookup.get("linked_references", []))}
    related_keys = {record.key for record in related}
    if st.session_state.get("reference_last_review_query") != query:
        if not st.session_state.get("reference_kept_selection", False):
            choices = [record.key for record in shown_by_key.values() if record.methods][:2] or [record.key for record in shown[:2]]
        st.session_state.reference_last_review_query = query
    if set(choices).difference(shown_by_key):
        for record in catalog:
            if record.key in choices:
                shown_by_key.setdefault(record.key, record)
        for result in st.session_state.get("reference_live_searches", {}).values():
            for record in result.records:
                if record.key in choices:
                    shown_by_key.setdefault(record.key, record)
    choices = [key for key in choices if key in shown_by_key]
    if not choices and st.session_state.get("reference_import_changed"):
        choices = [record.key for record in shown_by_key.values() if record.methods][:2] or [record.key for record in shown[:2]]
    st.session_state.reference_choices = choices
    st.session_state.reference_import_changed = False

    if not matches:
        st.info("이 검색어에 맞는 품목이 없습니다. 성분 영문명이나 FDA 신청번호를 넣어 보세요."
                if ko else "No matches. Try the ingredient name in English or an FDA application number.")
    elif len(matches) > RESULT_LIMIT:
        st.caption(f"검색 결과 {len(matches):,}개 중 상위 {RESULT_LIMIT}개 · 함량이나 제형으로 좁혀 보세요."
                   if ko else f"Showing the top {RESULT_LIMIT} of {len(matches):,} matches. Add a strength or dosage form to narrow the results.")
    else:
        st.caption(f"검색 결과 {len(matches)}개" if ko else f"{len(matches)} search results")

    if not shown_by_key:
        return
    with st.expander("개별 자료 · 상세 비교" if ko else "Individual references and detailed comparison", expanded=False):
        _render_product_method_bridge(matches, compendial, lang, go_to_page, prefix="reference_review")
        from method_reference_ui import render_comparison as render_material_comparison
        render_material_comparison(query, lang)
        def option_label(key: str) -> str:
            record = shown_by_key[key]
            context = (("완제 일반 각조 · " if ko else "General tablet monograph · ") if record.reference_type == "compendial" else
                       ("원료 참고 · " if ko else "Drug substance reference · ") if key in related_keys else "")
            return f"{context}{_title(record, lang)} · {_scope(record, lang)}"

        st.session_state.reference_comparison = choices
        selected = st.multiselect(
            "비교할 자료 (최대 2개)" if ko else "References to compare (up to 2)",
            options=list(shown_by_key),
            format_func=option_label,
            key="reference_comparison",
            max_selections=2,
            on_change=_remember_comparison,
            help="선택을 바꾸면 다른 검색어로 찾아도 비교에 남길 수 있습니다."
            if ko else "Choose references manually to keep them selected while searching again.",
        )
        if selected:
            chosen = [shown_by_key[key] for key in selected]
            from method_reference_ui import render_start_buttons
            render_start_buttons(chosen, lang, go_to_page)
            _render_comparison(chosen, lang)


@st.cache_data(ttl=24 * 3600, max_entries=2, show_spinner=False)
def _download_catalog(region: str) -> tuple[ProductReference, ...]:
    return load_fda_catalog() if region == "US" else load_ema_catalog()


def _reference_catalog() -> tuple[ProductReference, ...]:
    records = {record.key: record for record in (*STARTER_CATALOG, *SUPPLEMENTS)}
    for batch in st.session_state.get("reference_official_catalogs", {}).values():
        records.update((record.key, record) for record in batch)
    for record in st.session_state.get("reference_imported", ()):
        records.setdefault(record.key, record)
    return tuple(records.values())


@dataclass(frozen=True)
class _PublicLookup:
    records: tuple[ProductReference, ...]
    failed: tuple[str, ...]
    archived: bool


@st.cache_resource(show_spinner=False)
def _archive_catalog() -> tuple[ProductReference, ...]:
    return load_fda_archive()


@st.cache_data(ttl=3600, max_entries=128, show_spinner=False)
def _live_fda(query: str) -> tuple[ProductReference, ...]:
    return search_fda_products(query)


@st.cache_data(ttl=3600, max_entries=128, show_spinner=False)
def _live_rxnorm(query: str) -> tuple[ProductReference, ...]:
    return search_rxnorm_ingredients(query)


@st.cache_data(ttl=3600, max_entries=128, show_spinner=False)
def _live_mfds(query: str, service_key: str) -> tuple[ProductReference, ...]:
    return search_mfds_products(query, service_key)


def _fetch_public_lookup(query: str, *, english_query: bool, from_product: bool | None, key: str) -> _PublicLookup:
    records = []
    failed = []
    archived = False
    if key:
        try:
            records.extend(_live_mfds(query, key))
        except (MfdsLookupError, OSError, ValueError):
            failed.append("MFDS")
    if english_query:
        try:
            fda_products = _live_fda(query)
        except (OSError, ValueError):
            failed.append("Drugs@FDA")
            fda_products = ()
        records.extend(fda_products)
        found_ingredient = (search_ingredients(query, fda_products, from_product=False)
                            if from_product is False else fda_products)
        if from_product is not True and not found_ingredient:
            try:
                records.extend(_live_rxnorm(query))
            except (OSError, ValueError):
                failed.append("RxNorm")
        if "Drugs@FDA" in failed:
            try:
                historical = search_fda_archive(query, _archive_catalog())
            except (OSError, ValueError):
                failed.append("FDA archive")
            else:
                archived = bool(historical)
                records.extend(historical)
    return _PublicLookup(tuple(records), tuple(failed), archived)


def _catalog_for_query(
    query: str, catalog: tuple[ProductReference, ...], lang: str, *,
    widget_prefix: str, from_product: bool | None = None,
) -> tuple[ProductReference, ...]:
    """Look up catalog misses once per query, keeping local evidence available."""
    if from_product is None:
        matches = search_references(query, catalog)
    else:
        matches = search_ingredients(query, catalog, from_product=from_product)
    if matches:
        return catalog

    term = " ".join(normalize("NFKC", query).split())
    if not 2 <= len(term) <= 150 or not any(char.isalnum() for char in term):
        return catalog

    ko = lang == "ko"
    key = getenv("VCC_MFDS_SERVICE_KEY", "").strip()
    english_query = any("a" <= char <= "z" for char in term.casefold()) or (term.isascii() and term.isdigit())
    if not (key or english_query):
        st.caption("식약처 실시간 조회가 연결되기 전에는 영문 성분명으로 미국 공개 자료를 조회할 수 있습니다."
                   if ko else "Search U.S. public sources with the English ingredient name. Live MFDS lookup requires a configured connection.")
        return catalog

    attempts = st.session_state.setdefault("reference_live_searches", {})
    token = (term, from_product)
    if token not in attempts:
        with st.spinner("공식 자료를 조회하는 중입니다." if ko else "Searching official sources."):
            attempts[token] = _fetch_public_lookup(term, english_query=english_query, from_product=from_product, key=key)
        if len(attempts) > 12:
            attempts.pop(next(iter(attempts)))
    result = attempts[token]

    if result.failed:
        sources = ", ".join(result.failed)
        notice = (f"실시간 조회에 연결하지 못했습니다 · {sources}" if ko else f"Live lookup unavailable · {sources}")
        st.caption(notice)
        if result.archived:
            st.caption("2019년 FDA 보관본에서 찾은 품목을 표시합니다." if ko else "Showing matches from the 2019 FDA archive.")
        if st.button("실시간 조회 다시 시도" if ko else "Retry live lookup", key=f"{widget_prefix}_retry_lookup"):
            attempts.pop(token)
            st.rerun()

    return (*catalog, *result.records)


def render_ingredient_lookup(query: str, lang: str, *, from_product: bool, selection_key: str) -> None:
    """Browse the shared reference catalog without editing an analytical record."""
    ko = lang == "ko"
    st.markdown("### " + ("검색된 원료" if ko else "Matching ingredients"))
    if not query:
        st.info("제품명을 입력하면 연결된 원료를 찾을 수 있습니다." if ko
                else "Enter a product name to find its ingredients.")
        return

    catalog = _catalog_for_query(query, _reference_catalog(), lang, widget_prefix="am_reference",
                                 from_product=from_product)
    matches = search_ingredients(query, catalog, from_product=from_product)
    if not matches:
        st.info("현재 자료에서 일치하는 원료를 찾지 못했습니다. 성분 영문명이나 제품 표기를 확인하세요."
                if ko else "No matching ingredients in the current catalog. Check the English ingredient name or the product spelling.")
        if from_product and len(query) >= 4:
            names = {
                name.casefold(): name for record in catalog if record.kind == "product"
                for name in (record.name.en, record.name.ko, *record.aliases) if any(char.isalpha() for char in name)
            }
            if suggestions := get_close_matches(query.casefold(), names, n=2, cutoff=.72):
                label = "표기가 비슷한 검색어" if ko else "Similar names"
                st.caption(f"{label} · {', '.join(names[item] for item in suggestions)}")
        return

    def ingredient_label(key: str) -> str:
        name = matches[key].name
        return f"{name.ko} · {name.en}" if ko and name.ko != name.en else name.en

    options = sorted(matches, key=lambda key: (not matches[key].references, ingredient_label(key).casefold()))
    caption = (f"원료 {len(options):,}건 · 원료를 선택하면 수록된 기준과 시험방법을 볼 수 있습니다." if ko
               else f"{len(options):,} ingredients. Select one to view the criteria and methods on file.")
    st.caption(caption)
    choose = st.radio if len(options) <= 8 else st.selectbox
    selected = choose("원료 선택" if ko else "Select an ingredient", options, index=None,
                      key=selection_key, format_func=ingredient_label)
    if selected is None:
        return

    match = matches[selected]
    st.html(STYLE)
    if match.references:
        _render_comparison(list(match.references), lang)
    else:
        st.info("이 원료의 허용기준과 시험방법은 현재 수록된 자료에서 미확인입니다." if ko
                else "Acceptance criteria and methods for this ingredient are unconfirmed in the current sources.")

    if from_product:
        compendial = related_compendial_references(match.products, catalog)
        _render_product_method_bridge(match.products, compendial, lang, None, prefix=selection_key)

    if match.products:
        name = "관련 완제 품목 정보" if ko else "Related finished product identities"
        with st.expander(f"{name} ({len(match.products):,})", expanded=from_product):
            st.caption("품목의 포장업체·함량·제형은 각 원문을 확인하세요." if ko
                       else "Check each source for the product’s packager, strength and form.")
            for record in match.products[:RESULT_LIMIT]:
                st.html(_identity_html(record, lang))
            if len(match.products) > RESULT_LIMIT:
                st.caption(f"상위 {RESULT_LIMIT}건 표시" if ko else f"Showing the first {RESULT_LIMIT} records")


def _render_official_sources(lang: str, *, show_fda_upload: bool = False) -> None:
    ko = lang == "ko"
    with st.expander("공식 자료 연동" if ko else "Official data sources", icon=":material/database:"):
        st.caption(
            "FDA·EMA 품목 목록을 불러오면 성분명과 제품명 검색에 포함됩니다. 시험방법과 기준은 해당 근거가 확인된 항목에 표시됩니다."
            if ko else "Load FDA and EMA product lists to expand ingredient and product search. Methods and criteria appear for tests with supporting evidence."
        )
        catalogs = st.session_state.setdefault("reference_official_catalogs", {})
        for region, name, url in (("US", "Drugs@FDA", FDA_DATA_URL), ("EU", "EMA", EMA_DATA_URL)):
            action, source = st.columns(2)
            label = f"{name} 품목 불러오기" if ko else f"Load {name} medicines"
            if action.button(label, key=f"reference_sync_{region}", width="stretch"):
                try:
                    with st.spinner(label):
                        catalogs[region] = _download_catalog(region)
                except (OSError, ValueError):
                    st.error(
                        f"{name} 품목 목록을 불러올 수 없습니다. 공식 파일을 내려받아 적용할 수 있습니다."
                        if ko else f"Could not load the {name} list. Download the official file and use the file upload."
                    )
                else:
                    st.session_state.reference_import_changed = True
            source.link_button(f"{name} 공식 데이터" if ko else f"{name} official data", url)
            if region in catalogs:
                st.caption(f"{name} 품목 {len(catalogs[region]):,}건 연결"
                           if ko else f"{len(catalogs[region]):,} {name} entries connected")
        render_dmf_import(lang)
        if show_fda_upload and st.checkbox("FDA 파일 사용" if ko else "Use an FDA file", key="reference_fda_offline"):
            _render_import_controls(lang)
        if st.checkbox("EMA JSON 파일 사용" if ko else "Use an EMA JSON file", key="reference_ema_offline"):
            upload = st.file_uploader("EMA 품목 파일" if ko else "EMA medicine file", type=["json"],
                                      key="reference_ema_upload", max_upload_size=MAX_UPLOAD_BYTES // (1024 * 1024))
            if st.button("EMA 파일 적용" if ko else "Load EMA file", key="reference_ema_apply", disabled=upload is None):
                try:
                    catalogs["EU"] = parse_ema_catalog(upload.getvalue())
                except ValueError:
                    st.error("EMA 공식 Medicine pages JSON 파일을 사용하세요."
                             if ko else "Use the official EMA Medicine pages JSON file.")
                else:
                    st.session_state.reference_import_changed = True
                    st.rerun()
        links = st.container(horizontal=True)
        for label, url in (
            ("식약처 품목 허가정보 API" if ko else "MFDS product API", "https://www.data.go.kr/data/15095677/openapi.do"),
            ("대한민국약전" if ko else "Korean Pharmacopoeia", "https://nedrug.mfds.go.kr/PPBAG00"),
            ("USP–NF", "https://online.uspnf.com/"),
            ("EDQM Knowledge Database", "https://www.edqm.eu/en/knowledge-database"),
        ):
            links.link_button(label, url)


def _render_import(lang: str) -> None:
    ko = lang == "ko"
    with st.expander("FDA 품목 파일로 검색 범위 넓히기" if ko else "Expand search with an FDA product file", icon=":material/database:"):
        _render_import_controls(lang)


def _render_import_controls(lang: str) -> None:
    ko = lang == "ko"
    st.caption("FDA 공식 ZIP 또는 Products.txt를 불러오면 미국 품목 식별 정보를 검색할 수 있습니다. 시험법과 기준은 포함된 공개 근거의 범위에서 표시합니다."
               if ko else "Load an official FDA ZIP or Products.txt to find additional US product identities. Methods and limits require their own source evidence.")
    st.link_button("FDA 공식 파일 열기" if ko else "Open official FDA data files", FDA_DATA_URL)
    upload = st.file_uploader(
        "FDA 품목 파일" if ko else "FDA product file", type=["zip", "txt"], key="reference_fda_upload",
        max_upload_size=MAX_UPLOAD_BYTES // (1024 * 1024),
    )
    add, remove = st.columns(2)
    if add.button("파일 적용" if ko else "Load file", icon=":material/upload:", disabled=upload is None, key="reference_fda_load"):
        try:
            products = parse_fda_products(upload.getvalue())
        except ValueError:
            st.error("FDA 공식 ZIP 또는 탭으로 구분된 Products.txt 형식을 확인하세요."
                     if ko else "Use the official FDA ZIP or the tab-delimited Products.txt.")
        else:
            st.session_state.reference_imported = products
            st.session_state.reference_import_changed = True
    if remove.button("불러온 파일 제거" if ko else "Remove loaded file", key="reference_fda_remove",
                     disabled=not st.session_state.get("reference_imported")):
        st.session_state.pop("reference_imported", None)
        st.session_state.reference_import_changed = True
    if count := len(st.session_state.get("reference_imported", ())):
        st.success(f"FDA 품목 {count:,}개를 이 세션에서 검색할 수 있습니다."
                   if ko else f"{count:,} FDA product entries are searchable in this session.")

def _submit_query(prefix: str) -> None:
    _set_query(prefix, st.session_state.get(f"{prefix}_query_input", ""))


def _render_search(prefix: str, lang: str) -> None:
    ko = lang == "ko"
    query = st.session_state.get(f"{prefix}_query", "")
    widget = f"{prefix}_query_input"
    if widget not in st.session_state or st.session_state.get(f"{prefix}_bound_query") != query:
        _set_query(prefix, query)
    with st.container(key=f"{prefix}_search_controls"), st.form(f"{prefix}_search_form", border=False):
        field, submit = st.columns([4, 1])
        field.text_input("성분명 또는 제품명" if ko else "Active ingredient or product name",
                         placeholder="예: 텔미사르탄, 트윈스타 40/5" if ko else "e.g. telmisartan, Twynsta 40/5",
                         max_chars=150, key=widget)
        submit.form_submit_button(
            "검색" if ko else "Search", type="primary", width="stretch", icon=":material/search:",
            key=f"{prefix}_search", on_click=_submit_query, args=(prefix,),
        )
    if not query:
        examples = st.container(horizontal=True)
        examples.button(
            "텔미사르탄" if ko else "Telmisartan", icon=":material/search:", key=f"{prefix}_example_api",
            on_click=_set_query, args=(prefix, "텔미사르탄" if ko else "telmisartan"),
        )


def render(
    lang: str,
    go_to_page: Callable[[str], None],
    go_to_landing: Callable[[], None],
    *,
    review: bool = False,
) -> None:
    ko = lang == "ko"
    st.html(STYLE)
    actions = st.container(horizontal=True)
    actions.button("시작 화면" if ko else "Home", icon=":material/home:", key="reference_home", on_click=go_to_landing)
    if review:
        actions.button("국가별 요약" if ko else "Country overview", icon=":material/arrow_back:",
                       key="reference_back_to_countries", on_click=go_to_page, args=("reference",))
        actions.button("분석법 작업공간" if ko else "Analytical methods", icon=":material/science:",
                       key="reference_to_method", on_click=go_to_page, args=("method",))
    else:
        actions.button("기시법 검토" if ko else "Review methods", icon=":material/arrow_forward:",
                       key="reference_open_review", on_click=_open_review, args=(go_to_page,))
    actions.button("문서 추출" if ko else "Document extraction", icon=":material/document_scanner:",
                   key="reference_open_extract", on_click=go_to_page, args=("extract",))
    actions.button("밸리데이션 분석" if ko else "Validation analysis", icon=":material/analytics:",
                   key="reference_to_validation", on_click=go_to_page, args=("validation",),
                   help="분석할 원자료와 기준을 직접 선택합니다." if ko else "Select your source data and limits in validation.")

    if review:
        with st.container(key="reference_heading"):
            st.title("기시법 검토" if ko else "Review methods and criteria")
        st.session_state.setdefault("reference_review_query", st.session_state.get("reference_query", ""))
        _render_search("reference_review", lang)
        results = st.container()
        _render_official_sources(lang)
        _render_import(lang)
        with results:
            _render_review_results(_reference_catalog(), lang, go_to_page)
            links = st.container(horizontal=True)
            links.link_button("Drugs@FDA 원문 검색" if ko else "Search Drugs@FDA", FDA_SEARCH_URL, icon=":material/open_in_new:")
            links.link_button("FDA 공개 용출 시험법" if ko else "FDA public dissolution methods", FDA_DISSOLUTION_URL,
                              icon=":material/open_in_new:")
    else:
        with st.container(key="reference_heading"):
            st.title("성분별 기준·시험방법" if ko else "Standards and methods by ingredient")
            st.caption("국가·지역별 공개 근거 · 시험방법은 요약으로 표시" if ko
                       else "Public references by country or region, with method summaries")
        _render_search("reference", lang)
        results = st.container()
        _render_official_sources(lang, show_fda_upload=True)
        with results:
            _render_country_overview(_reference_catalog(), lang, go_to_page)
