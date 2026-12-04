"""Public analytical-method and specification comparison."""

from collections import Counter
from collections.abc import Callable
from html import escape
from urllib.parse import urlsplit

import streamlit as st

from fda_product_import import MAX_UPLOAD_BYTES, parse_fda_products
from fda_reference_catalog import STARTER_CATALOG, MethodReference, ProductReference, ReferenceSource, search_references


RESULT_LIMIT = 30
FDA_DATA_URL = "https://www.fda.gov/drugs/drug-approvals-and-databases/drugsfda-data-files"
FDA_SEARCH_URL = "https://www.accessdata.fda.gov/scripts/cder/daf/"
FDA_DISSOLUTION_URL = "https://www.accessdata.fda.gov/scripts/cder/dissolution/"

STYLE = """
<style>
.ref-hero {
  padding: clamp(18px, 3.6vw, 30px);
  border-radius: 18px;
  background: linear-gradient(115deg, #102f3d, #205950);
  color: #fff;
}
.ref-hero .ref-brand { color: #b4e2d9; font-size: .8rem; font-weight: 700; }
.ref-hero h1 { color: #fff; padding: 0; margin: 5px 0; font-size: clamp(1.45rem, 3.5vw, 2.45rem); overflow-wrap: anywhere; }
.ref-hero p { color: #e0f1ec; margin: 4px 0 0; }
.st-key-reference_search_controls [data-testid="stHorizontalBlock"] {
  display: grid; grid-template-columns: minmax(0, 4fr) minmax(110px, 1fr); align-items: end; gap: 8px;
}
.st-key-reference_search_controls [data-testid="stColumn"] { width: 100% !important; min-width: 0 !important; }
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
.ref-test-name { margin: 12px 0 1px; color: #183642; padding: 0; font-size: 1rem; }
@media (max-width: 620px) {
  .st-key-reference_search_controls [data-testid="stHorizontalBlock"] { grid-template-columns: 1fr; }
  .ref-grid { grid-template-columns: 1fr; gap: 8px; }
}
</style>
"""


def _title(record: ProductReference, lang: str) -> str:
    return " · ".join(part for part in (record.name.text(lang), record.strength) if part)


def _scope(record: ProductReference, lang: str) -> str:
    jurisdictions = {"KR": ("대한민국", "Korea"), "US": ("미국", "United States"), "EU": ("유럽연합", "European Union")}
    kinds = {"api": ("원료", "Drug substance"), "product": ("완제", "Drug product")}
    index = 0 if lang == "ko" else 1
    return " · ".join((jurisdictions[record.jurisdiction][index], kinds[record.kind][index]))


def _source_html(source: ReferenceSource, lang: str) -> str:
    parts = [source.title.text(lang), source.identifier, source.version]
    if source.locator is not None:
        parts.append(source.locator.text(lang))
    label = escape(" · ".join(part for part in parts if part))
    parsed = urlsplit(source.url)
    if parsed.scheme == "https" and parsed.hostname and parsed.username is None and parsed.password is None:
        label = f'<a href="{escape(source.url, quote=True)}" rel="noopener noreferrer" target="_blank">{label} ↗</a>'
    return f'<small class="ref-source">{label}</small>'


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


def _method_html(references: list[MethodReference], record: ProductReference, lang: str) -> str:
    ko = lang == "ko"
    unknown = "이 출처에서 미확인" if ko else "Unconfirmed in this source"
    fields = ("시험법", "허용기준") if ko else ("Test method", "Acceptance criterion")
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
            for field, value in zip(fields, (method, criteria))
        )
        methods.append(f'<div class="ref-method">{scope}<dl>{values}</dl>{source}</div>')
    return (
        '<article class="ref-card">'
        f'<span class="ref-item">{escape(_title(record, lang))} · {escape(_scope(record, lang))}</span>'
        + "".join(methods) + "</article>"
    )


def _render_comparison(records: list[ProductReference], lang: str) -> None:
    ko = lang == "ko"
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
        cards = "".join(_method_html([ref for ref in record.methods if ref.test.en == test], record, lang)
                        for record in records)
        st.html(f'<h3 class="ref-test-name">{escape(tests[test])}</h3>{grid}{cards}</div>')


def _set_query(query: str) -> None:
    st.session_state.reference_query = query.strip()
    st.session_state.reference_query_input = query


def _remember_comparison() -> None:
    st.session_state.reference_choices = list(st.session_state.reference_comparison)
    st.session_state.reference_kept_selection = bool(st.session_state.reference_choices)


def _render_search_results(catalog: tuple[ProductReference, ...], lang: str) -> None:
    ko = lang == "ko"
    query = st.session_state.get("reference_query", "")
    if not query:
        return

    matches = search_references(query, catalog)
    shown = matches[:RESULT_LIMIT]
    choices = st.session_state.get("reference_choices", [])
    shown_by_key = {record.key: record for record in shown}
    if st.session_state.get("reference_last_query") != query:
        if not st.session_state.get("reference_kept_selection", False):
            choices = [record.key for record in shown[:2]]
        st.session_state.reference_last_query = query
    if set(choices).difference(shown_by_key):
        for record in catalog:
            if record.key in choices:
                shown_by_key.setdefault(record.key, record)
    choices = [key for key in choices if key in shown_by_key]
    if not choices and st.session_state.get("reference_import_changed"):
        choices = [record.key for record in shown[:2]]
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
    st.session_state.reference_comparison = choices
    selected = st.multiselect(
        "비교할 자료 (최대 2개)" if ko else "References to compare (up to 2)",
        options=list(shown_by_key),
        format_func=lambda key: f"{_title(shown_by_key[key], lang)} · {_scope(shown_by_key[key], lang)}",
        key="reference_comparison",
        max_selections=2,
        on_change=_remember_comparison,
        help="선택을 바꾸면 다른 검색어로 찾아도 비교에 남길 수 있습니다."
        if ko else "Choose references manually to keep them selected while searching again.",
    )
    if selected:
        _render_comparison([shown_by_key[key] for key in selected], lang)


def _render_import(lang: str) -> None:
    ko = lang == "ko"
    with st.expander("FDA 품목 파일로 검색 범위 넓히기" if ko else "Expand search with an FDA product file", icon=":material/database:"):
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


def render(lang: str, go_to_page: Callable[[str], None], go_to_landing: Callable[[], None]) -> None:
    ko = lang == "ko"
    actions = st.container(horizontal=True)
    actions.button("시작 화면" if ko else "Home", icon=":material/arrow_back:", key="reference_home", on_click=go_to_landing)
    actions.button("분석법 작업공간" if ko else "Analytical methods", icon=":material/science:",
                   key="reference_to_method", on_click=go_to_page, args=("method",))
    title = "기시법·허용기준 비교" if ko else "Compare methods and acceptance criteria"
    summary = ("성분명이나 제품명으로 찾아 공개 근거를 나란히 확인하세요."
               if ko else "Search by ingredient or product name and view the public evidence side by side.")
    st.html(
        STYLE + '<section class="ref-hero"><span class="ref-brand">ToxiGuard VCC</span>'
        f'<h1>{escape(title)}</h1><p>{escape(summary)}</p></section>'
    )
    st.caption("초기 공개 출처 모음 · FDA 품목 파일로 검색을 확장할 수 있습니다."
               if ko else "Starter collection of public sources. Load FDA product data to expand the search.")
    st.session_state.setdefault("reference_query_input", st.session_state.get("reference_query", ""))
    with st.container(key="reference_search_controls"), st.form("reference_search_form", border=False):
        field, submit = st.columns([4, 1])
        entered = field.text_input("성분명 또는 제품명" if ko else "Active ingredient or product name",
                                   placeholder="예: 텔미사르탄, 트윈스타" if ko else "e.g. telmisartan, Twynsta",
                                   max_chars=150, key="reference_query_input")
        if submit.form_submit_button("검색" if ko else "Search", type="primary", width="stretch", icon=":material/search:", key="reference_search"):
            st.session_state.reference_query = entered.strip()
    if not st.session_state.get("reference_query"):
        examples = st.container(horizontal=True)
        examples.button("텔미사르탄" if ko else "Telmisartan", icon=":material/search:", key="reference_example_api",
                        on_click=_set_query, args=("텔미사르탄" if ko else "telmisartan",))
        examples.button("트윈스타" if ko else "Twynsta", icon=":material/search:", key="reference_example_product",
                        on_click=_set_query, args=("트윈스타" if ko else "Twynsta",))
    results = st.container()
    _render_import(lang)
    with results:
        _render_search_results((*STARTER_CATALOG, *st.session_state.get("reference_imported", ())), lang)
        links = st.container(horizontal=True)
        links.link_button("Drugs@FDA 원문 검색" if ko else "Search Drugs@FDA", FDA_SEARCH_URL, icon=":material/open_in_new:")
        links.link_button("FDA 공개 용출 시험법" if ko else "FDA public dissolution methods", FDA_DISSOLUTION_URL,
                          icon=":material/open_in_new:")
