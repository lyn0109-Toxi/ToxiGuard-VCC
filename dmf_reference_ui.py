"""DMF holder and reference status in the VCC search results."""

from collections import defaultdict
from html import escape
from zipfile import BadZipFile

import streamlit as st
from xlrd import XLRDError

from dmf_reference import DMF_LIST, DMF_MAX_MB, DMF_REFERENCE, parse_dmf_file, search_dmfs

STYLE = """
<style>
[data-testid="stHtml"] .dmf-panel {
  color-scheme: light; padding:clamp(16px,3vw,28px); color:#172d37;
  background:linear-gradient(145deg,#edf7f4 0,#f7faf9 58%);
  border:1px solid #b6d3cc; border-radius:18px; overflow-wrap:anywhere;
}
.dmf-panel h2 {margin:0; padding:0; font-size:clamp(1.2rem,2.5vw,1.55rem); line-height:1.3}
.dmf-panel h3 {margin:20px 0 8px; padding:0; font-size:1rem}
.dmf-panel p {margin:9px 0 0; color:#3a535e; line-height:1.55}
.dmf-metrics {
  display:grid; grid-template-columns:repeat(3,minmax(0,1fr));
  gap:10px; margin:15px 0 0;
}
.dmf-stat {
  display:flex; flex-direction:column; justify-content:space-between; gap:8px;
  min-width:0; background:#fff; border:1px solid #c7ddd8; border-top:3px solid #387e73;
  border-radius:11px; padding:12px 14px;
}
.dmf-stat:last-child {background:#e0f2eb; border-color:#9cc9bc; border-top-color:#246b5a}
.dmf-stat span {color:#284954; font-weight:650; font-size:.88rem; line-height:1.35}
.dmf-stat strong {font-size:clamp(1.45rem,4vw,2.05rem); line-height:1.1; color:#123f37; font-variant-numeric:tabular-nums}
.dmf-stat strong.dmf-unavailable {font-size:.92rem; line-height:1.4}
.dmf-holder {background:#fff; border:1px solid #c7dad6; border-radius:11px; margin:8px 0}
.dmf-holder[open] {border-color:#80afa4}
.dmf-holder summary {cursor:pointer; padding:12px 14px; color:#20483f}
.dmf-holder summary:hover {background:#f0f8f5; border-radius:10px}
.dmf-holder summary:focus-visible {outline:2px solid #246b5a; outline-offset:2px; border-radius:10px}
.dmf-holder-main {display:inline-flex; max-width:calc(100% - 24px); align-items:baseline; flex-wrap:wrap; gap:4px 10px}
.dmf-holder-main strong {color:#172d37; font-size:1rem}
.dmf-holder-count {color:#425a64; font-size:.85rem; font-variant-numeric:tabular-nums}
.dmf-tags {display:flex; flex-wrap:wrap; gap:6px; margin-top:8px}
.dmf-holder summary .dmf-tags {margin-left:16px}
.dmf-holder article {border-top:1px solid #dce9e5; padding:12px 14px 13px 30px}
.dmf-record {display:flex; flex-wrap:wrap; align-items:baseline; gap:4px 10px; line-height:1.45}
.dmf-record strong {color:#123f37; white-space:nowrap; font-variant-numeric:tabular-nums}
.dmf-tag {
  display:inline-block; padding:3px 8px; border-radius:5px;
  background:#ebf0f2; color:#344e59; font-size:.82rem; line-height:1.35;
}
.dmf-tag.yes {background:#d5efe3; color:#154d3a}
.dmf-tag.inactive {background:#faecd8; color:#643d17}
.dmf-sources {display:flex; gap:7px 14px; flex-wrap:wrap; margin-top:14px; font-size:.84rem; color:#3a535e}
.dmf-sources a {color:#145b55; text-decoration:underline; text-underline-offset:.18em}
.dmf-sources span {flex-basis:100%}
@media(max-width:440px) {
  .dmf-metrics {gap:6px}
  .dmf-stat {padding:8px; gap:6px}
  .dmf-stat span {font-size:.79rem}
  .dmf-holder summary {padding:10px}
  .dmf-holder article {padding:10px 10px 11px 18px}
}
@media(prefers-reduced-motion:no-preference) {
  .dmf-panel {animation:dmf-enter .26s ease-out both}
  .dmf-holder[open] article {animation:dmf-enter .18s ease-out both}
}
@keyframes dmf-enter {from {opacity:.65; transform:translateY(4px)} to {opacity:1; transform:translateY(0)}}
</style>
"""


def render_dmf_import(lang):
    ko = lang == "ko"
    st.link_button("FDA 전체 DMF 목록" if ko else "FDA total DMF list", DMF_LIST)
    st.link_button("ANDA 참조 가능 목록" if ko else "ANDA reference list", DMF_REFERENCE)
    if not st.checkbox("DMF 파일 사용" if ko else "Use DMF files", key="dmf_upload_enabled"):
        return
    for reference, label in ((False, "FDA 전체 DMF 목록" if ko else "FDA total DMF list"),
                             (True, "ANDA 참조 가능 목록" if ko else "ANDA reference list")):
        key = "dmf_available" if reference else "dmf_records"
        up = st.file_uploader(label, type=["xls", "xlsx", "csv"], key=f"{key}_file", max_upload_size=DMF_MAX_MB)
        if st.button(("적용 " if ko else "Load ") + label, key=f"{key}_load", disabled=up is None):
            try:
                records = parse_dmf_file(up.getvalue(), reference_list=reference)
            except (ValueError, OSError, XLRDError, BadZipFile, KeyError, TypeError):
                st.error("파일 형식과 목록 종류를 확인하세요." if ko else "Check the file format and list type.")
            else:
                st.session_state[key] = records
                st.session_state[f"{key}_name"] = up.name
        if key in st.session_state:
            st.caption(f"{st.session_state[f'{key}_name']} · {len(st.session_state[key]):,}")


def render_dmf_results(query, aliases, lang):
    ko = lang == "ko"
    heading = "미국 원료 DMF 보유사" if ko else "US drug substance DMF holders"
    catalog = st.session_state.get("dmf_records")
    available = st.session_state.get("dmf_available")
    if catalog is None:
        note = ("공식 자료 연동에서 FDA DMF 목록을 불러오면 검색할 수 있습니다."
                if ko else "Load the FDA DMF list under Official data sources to search holders.")
        st.html(f'{STYLE}<section class="dmf-panel"><h2>{heading}</h2><p>{note}</p></section>')
        return

    rows = list(search_dmfs(catalog.values(), (query, *aliases)))
    if not rows:
        st.html(f'{STYLE}<section class="dmf-panel"><h2>{heading}</h2><p>'
                + ("불러온 목록에서 일치하는 DMF 제목을 찾지 못했습니다." if ko
                   else "No matching DMF titles in the loaded list.") + "</p></section>")
        return

    groups = defaultdict(list)
    for row in sorted(rows, key=lambda row: (row.number not in (available or ()), row.holder.casefold(), row.number)):
        groups[row.holder].append(row)
    active = sum(row.status in {"a", "active"} for row in rows)
    unknown_count = "목록 미연동" if ko else "List not loaded"
    nref = sum(row.number in available for row in rows) if available is not None else None
    active_text = "활성" if ko else "Active"
    pending = "공급·LOA 미확인" if ko else "Supply and LOA unconfirmed"
    reference_label = "ANDA 참조 가능" if ko else "ANDA referenceable"
    details = []
    for holder, entries in groups.items():
        cards = []
        for row in entries:
            is_active = row.status in {"a", "active"}
            inactive = row.status in {"i", "inactive"}
            status = active_text if is_active else (
                ("비활성" if ko else "Inactive") if inactive else ("상태 미확인" if ko else "Activity unconfirmed"))
            listed = available is not None and row.number in available
            ref = (("ANDA 참조 가능" if ko else "Available for ANDA reference") if listed else
                   ("참조 목록 미등재" if ko else "Unlisted in reference file") if available is not None else
                   ("참조 가능 미확인" if ko else "Reference status unconfirmed"))
            cards.append(
                f'<article><div class="dmf-record"><strong>DMF {row.number}</strong><span>{escape(row.subject)}</span></div>'
                '<div class="dmf-tags">'
                f'<span class="dmf-tag {"yes" if is_active else "inactive" if inactive else ""}">{status}</span>'
                f'<span class="dmf-tag {"yes" if listed else ""}">{ref}</span>'
                f'<span class="dmf-tag">{pending}</span></div></article>'
            )
        holder_active = sum(row.status in {"a", "active"} for row in entries)
        holder_reference = (f"{reference_label} {sum(row.number in available for row in entries):,}"
                            if available is not None else ("참조 목록 미연동" if ko else "Reference list not loaded"))
        details.append(
            f'<details class="dmf-holder"><summary><span class="dmf-holder-main"><strong>{escape(holder)}</strong>'
            f'<span class="dmf-holder-count">DMF {len(entries):,}</span></span><span class="dmf-tags">'
            f'<span class="dmf-tag">{active_text} {holder_active:,}</span>'
            f'<span class="dmf-tag {"yes" if available and any(row.number in available for row in entries) else ""}">{holder_reference}</span></span>'
            f'</summary>{"".join(cards)}</details>'
        )
    metrics = (
        ("보유사" if ko else "Holders", len(groups)),
        ("활성 DMF" if ko else "Active DMFs", active),
        ("ANDA 참조 가능 DMF" if ko else "ANDA-referenceable DMFs", nref),
    )
    counts = "".join(
        f'<div class="dmf-stat"><span>{label}</span><strong>{value:,}</strong></div>' if value is not None
        else f'<div class="dmf-stat"><span>{label}</span><strong class="dmf-unavailable">{unknown_count}</strong></div>'
        for label, value in metrics
    )
    list_heading = "회사별 DMF" if ko else "DMFs by holder"
    note = ("FDA 제목과 일치하는 Type II 후보입니다. 원료 형태, 실제 공급, LOA 발급은 보유사 확인이 필요합니다."
            if ko else "Type II candidates match FDA titles. Confirm the material form, supply, and LOA with the holder.")
    source_names = " · ".join(escape(st.session_state.get(f"{key}_name", ""))
                              for key in ("dmf_records", "dmf_available") if key in st.session_state)
    st.html(f'{STYLE}<section class="dmf-panel"><h2>{heading}</h2><div class="dmf-metrics">{counts}</div>'
            f'<p>{note}</p><h3>{list_heading}</h3>{"".join(details)}<div class="dmf-sources">'
            f'<a href="{DMF_LIST}" target="_blank" rel="noopener noreferrer">FDA DMF List</a>'
            f'<a href="{DMF_REFERENCE}" target="_blank" rel="noopener noreferrer">FDA Available for Reference</a>'
            f'<span>{source_names}</span></div></section>')
