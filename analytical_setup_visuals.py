"""Small compendial setup visuals; source facts are supplied by the caller.

Read-only HTML fragments for st.html. The flow denotes evidence connections,
never completion, method validation, analytical results or batch approval.
"""
from __future__ import annotations

from base64 import b64encode
from html import escape

__all__ = ["theme_css", "setup_hero", "method_snapshot", "compendial_map", "parameter_tiles"]

_CSS = """
<style>
.asv {--asv-ink:#173d46;--asv-muted:#5b747c;--asv-line:#dce8e3;--asv-teal:#168a7b;--asv-amber:#986a29;color:var(--asv-ink);font-family:inherit;min-width:0;max-width:100%;margin:0 0 14px;}
.asv * {box-sizing:border-box;min-width:0;}
.asv .asv-hero {display:grid;grid-template-columns:minmax(0,.95fr) minmax(0,1.3fr);align-items:center;gap:25px;padding:22px 25px;border:1px solid #cce0e3;border-radius:17px;background:linear-gradient(115deg,#edf7f4,#f7fbfc 70%);}
.asv .asv-eyebrow {font-size:.67rem;font-weight:700;letter-spacing:.08em;color:#3b7976;margin:0 0 7px;}
.asv .asv-name {margin:0;padding:0;font-size:clamp(1.35rem,2.3vw,1.85rem);font-weight:700;line-height:1.3;color:var(--asv-ink);letter-spacing:-.035em;overflow-wrap:anywhere;}
.asv .asv-context {display:flex;flex-wrap:wrap;gap:7px 12px;margin-top:10px;color:#4e707d;font-size:.76rem;line-height:1.65;overflow-wrap:anywhere;}
.asv .asv-count {display:inline-flex;align-items:center;padding:2px 8px;border:1px solid #c4d9df;border-radius:20px;background:#fff;color:#315f70;font-size:.71rem;white-space:normal;}
.asv .asv-source {font-size:.76rem;line-height:1.6;overflow-wrap:anywhere;}
.asv .asv-source-label {font-weight:650;color:#216f6a;margin-right:6px;}
.asv .asv-flow {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;list-style:none;padding:0!important;margin:0!important;}
.asv .asv-flow li {position:relative;text-align:center;padding:3px 0;margin:0;}
.asv .asv-icon {display:grid;place-items:center;width:38px;height:38px;border:1px solid #bed9d4;background:#fff;border-radius:12px;margin:0 auto 8px;position:relative;z-index:1;}
.asv .asv-icon img {display:block;width:21px;height:21px;}
.asv .asv-flow-label {display:block;font-size:.77rem;font-weight:650;line-height:1.5;color:#315d69;overflow-wrap:anywhere;}
.asv .asv-step-number {display:block;margin-top:3px;font-size:.62rem;color:#67858f;font-variant-numeric:tabular-nums;}
.asv .asv-connect {position:absolute;top:21px;left:calc(50% + 23px);width:max(0px,calc(100% - 32px));height:2px;}
.asv .asv-connect::before {content:"";display:block;width:100%;height:2px;background:#78aba7;transform-origin:left;}
.asv .asv-connect::after {content:"";position:absolute;top:-2px;width:6px;height:6px;border-radius:50%;background:#0b827b;opacity:0;left:0;}
.asv .asv-flow-note {text-align:right;margin:8px 0 0;font-size:.67rem;line-height:1.5;color:#647e89;}
.asv .asv-snapshot {border:1px solid var(--asv-line);border-radius:14px;padding:18px 20px;background:#fff;box-shadow:0 4px 15px #17384b04;}
.asv .asv-snapshot-title {font-size:1.05rem;font-weight:700;line-height:1.5;margin:0 0 12px;padding:0;color:var(--asv-ink);overflow-wrap:anywhere;}
.asv .asv-method-fields {display:grid;grid-template-columns:minmax(0,.9fr) minmax(0,1.1fr);gap:12px;margin:0;}
.asv .asv-method-fields>div {border:1px solid #e0eaed;border-radius:10px;padding:12px 14px;background:#f8fbfc;}
.asv .asv-method-fields dt {font-size:.7rem;font-weight:650;color:#64808b;margin:0 0 6px;}
.asv .asv-method-fields dd {font-size:.84rem;line-height:1.7;color:#294f61;margin:0;white-space:pre-line;overflow-wrap:anywhere;}
.asv .asv-method-fields>div:first-child {background:#e7f4ef;border-color:#c9e1d8;}
.asv .asv-method-fields>div:first-child dd {font-size:1.2rem;font-weight:700;color:#146b5d;letter-spacing:-.025em;}
.asv .asv-method-fields>div:nth-child(2) {background:#f6f4fa;border-color:#e2ddec;}
.asv .asv-method-details {margin:0;}
.asv .asv-method-details summary {cursor:pointer;color:#6c5b95;font-size:.79rem;font-weight:600;line-height:1.6;}
.asv .asv-method-details summary:focus-visible {outline:2px solid #8878b6;outline-offset:3px;}
.asv .asv-method-details div {padding-top:9px;color:#4e6571;font-size:.8rem;line-height:1.8;white-space:pre-line;}
.asv .asv-location {border-top:1px solid #e1eaed;margin-top:12px;padding-top:10px;color:#647e89;font-size:.72rem;line-height:1.6;overflow-wrap:anywhere;}
.asv .asv-pending {color:#8a601b;}
.asv .asv-map-heading {display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin:0 0 10px;}
.asv .asv-map-heading h3 {font-size:.95rem;font-weight:700;margin:0;padding:0;color:var(--asv-ink);}
.asv .asv-map-heading small {font-size:.69rem;color:#647e89;}
.asv .asv-grid {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px;list-style:none;margin:0!important;padding:0!important;}
.asv .asv-card {position:relative;min-height:110px;border:1px solid #d7e5e9;border-radius:12px;padding:15px 16px;background:#fff;}
.asv .asv-card[aria-current="true"] {border-color:#83bcb0;background:#edf7f3;box-shadow:inset 3px 0 #148579;}
.asv .asv-card-label {font-size:.85rem;font-weight:700;line-height:1.5;margin:0 0 7px;color:#284e5f;overflow-wrap:anywhere;}
.asv .asv-card-criterion {font-size:.8rem;line-height:1.65;margin:0;color:#4f6e7c;white-space:pre-line;overflow-wrap:anywhere;}
.asv .asv-card-source {display:block;font-size:.66rem;line-height:1.6;margin-top:10px;color:#718995;overflow-wrap:anywhere;}
.asv .asv-map-note {font-size:.7rem;line-height:1.6;color:#647e89;margin:9px 0 0;}
.asv.asv-parameter-wrap {container-type:inline-size;}
.asv .asv-parameters {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;padding:0;margin:0;}
.asv .asv-parameter {position:relative;border:1px solid #dce8e3;border-radius:15px;padding:18px 18px 16px;background:linear-gradient(145deg,#fff,#f7faf8);box-shadow:0 3px 12px #173d4603;overflow:hidden;}
.asv .asv-parameter::before {content:"";position:absolute;left:0;right:0;top:0;height:3px;background:#168a7b;opacity:.6;}
.asv .asv-parameter:nth-child(3n+2)::before {background:#8878b6;}
.asv .asv-parameter:nth-child(3n)::before {background:#c9924e;}
.asv .asv-parameter dt {font-size:.73rem;font-weight:650;color:#587685;line-height:1.5;margin:0 0 8px;overflow-wrap:anywhere;}
.asv .asv-parameter dd {margin:0;}
.asv .asv-parameter-value {display:block;min-height:1.3em;font-size:clamp(1.5rem,2.4vw,1.95rem);font-weight:750;line-height:1.3;letter-spacing:-.035em;color:#173d46;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;white-space:pre-wrap;}
.asv .asv-parameter-detail {display:block;margin-top:8px;font-size:.73rem;line-height:1.6;color:#617e8b;overflow-wrap:anywhere;white-space:pre-line;}
.asv .asv-parameter-missing {color:#8a6b39;font-size:.9rem;font-weight:500;letter-spacing:0;}
.asv .asv-empty {padding:18px 20px;border:1px dashed #cbdce2;border-radius:12px;color:#667f8a;font-size:.86rem;line-height:1.7;background:#f9fbfc;}
@keyframes asv-enter {from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
@keyframes asv-link {from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes asv-signal {0%{left:0;opacity:0}12%{opacity:1}85%{opacity:1}100%{left:100%;opacity:0}}
@media(prefers-reduced-motion:no-preference) {
 .asv.asv-animated .asv-hero {animation:asv-enter 360ms ease-out 1 backwards;}
 .asv.asv-animated .asv-connect::before {animation:asv-link 600ms ease-out var(--asv-delay,100ms) 1 backwards;}
 .asv.asv-animated .asv-connect::after {animation:asv-signal 600ms linear var(--asv-delay,100ms) 1 both;}
 .asv.asv-animated .asv-card {animation:asv-enter 300ms ease-out var(--asv-delay,0ms) 1 backwards;}
 .asv.asv-animated .asv-parameter {animation:asv-enter 300ms ease-out var(--asv-delay,0ms) 1 backwards;}
 .asv .asv-card {transition:border-color 160ms ease,box-shadow 160ms ease;}
 .asv .asv-card:hover {border-color:#93bdb5;box-shadow:0 5px 13px #17384b08;}
}
@media(max-width:850px) {.asv .asv-hero{grid-template-columns:1fr;gap:19px}.asv .asv-flow-note{text-align:left}.asv .asv-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:480px) {.asv .asv-hero{padding:19px 17px}.asv .asv-flow{grid-template-columns:repeat(2,minmax(0,1fr));gap:16px 14px}.asv .asv-flow li:nth-child(2) .asv-connect{display:none}.asv .asv-method-fields{grid-template-columns:1fr}.asv .asv-snapshot{padding:16px}.asv .asv-card{padding:12px;min-height:115px}.asv .asv-map-heading{align-items:start;flex-direction:column;gap:4px}.asv .asv-name{font-size:1.4rem}.asv .asv-flow-note{font-size:.65rem}}
@media(max-width:600px) {.asv .asv-parameters{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.asv .asv-parameter{padding:14px 12px;}}
@media(max-width:340px) {.asv .asv-parameters{grid-template-columns:1fr;}}
@container(min-width:1100px) {.asv .asv-parameters{grid-template-columns:repeat(4,minmax(0,1fr));}}
@container(max-width:680px) {.asv .asv-parameters{grid-template-columns:repeat(2,minmax(0,1fr));}}
@container(max-width:310px) {.asv .asv-parameters{grid-template-columns:1fr;}}
@media(prefers-reduced-motion:reduce) {
 .asv.asv-animated .asv-hero,.asv.asv-animated .asv-card,.asv.asv-animated .asv-parameter,.asv.asv-animated .asv-connect::before,.asv.asv-animated .asv-connect::after {animation:none!important;transition:none!important;transform:none!important;}
 .asv .asv-connect::after {display:none!important;}
 .asv .asv-card,.asv .asv-card:hover {transition:none!important;transform:none!important;}
}
</style>
"""


def _plain(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "\n".join(_plain(item) for item in value)
    return str(value)


def _escape(value) -> str:
    return escape(_plain(value), quote=True)


def _t(lang, korean, english):
    return korean if lang == "ko" else english


def _icon(kind: str) -> str:
    artwork = {
        "source": '<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v5h4M9 12h6m-6 4h6"/>',
        "tests": '<path d="M8 3h8M10 3v6L5 18a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M8 15h8"/>',
        "prep": '<path d="M7 3v13a5 5 0 0 0 10 0V3M5 3h14M7 13h10M10 7h3m-3 3h3"/>',
        "record": '<rect x="5" y="5" width="14" height="16" rx="2"/><path d="M9 5V3h6v2M9 11h6m-6 4h6m-6 3h4"/>',
    }[kind]
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           'stroke="#2b7b75" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">' + artwork + '</svg>')
    uri = "data:image/svg+xml;base64," + b64encode(svg.encode()).decode()
    return f'<img src="{uri}" alt="" aria-hidden="true"/>'


def theme_css() -> str:
    return _CSS


def setup_hero(name, source="", scope="", test_count=None, lang="ko", animate=True) -> str:
    """Four fixed investigation stages; count is supplied, never inferred."""
    stages = (("source", "약전 원문", "Source"), ("tests", "선정 시험", "Selected tests"),
              ("prep", "조제 조건", "Preparation"), ("record", "검토 기록", "Review record"))
    flow = []
    for i, (icon, ko, en) in enumerate(stages):
        connector = f'<span class="asv-connect" style="--asv-delay:{100 + i * 650}ms" aria-hidden="true"></span>' if i < 3 else ""
        flow.append(f'<li><span class="asv-icon">{_icon(icon)}</span>{connector}'
                    f'<span class="asv-flow-label">{_escape(_t(lang, ko, en))}</span><span class="asv-step-number">{i + 1:02}</span></li>')
    count = "" if test_count is None else f'<span class="asv-count">{_escape(_t(lang, "선정 시험", "Selected tests"))} {_escape(test_count)}</span>'
    source_text = _plain(source) or _t(lang, "원문 선택 전", "Source not selected")
    scope_text = _plain(scope) or _t(lang, "적용 범위 확인 전", "Scope to confirm")
    return (f'<section class="asv {"asv-animated" if animate else "asv-static"}"><div class="asv-hero">'
            '<div><p class="asv-eyebrow">COMPENDIAL SETUP</p>'
            f'<h2 class="asv-name">{_escape(_plain(name) or _t(lang, "분석법 설정", "Analytical setup"))}</h2>'
            f'<div class="asv-context"><span>{_escape(scope_text)}</span>{count}</div>'
            f'<div class="asv-context asv-source"><span><span class="asv-source-label">{_escape(_t(lang, "출처", "Source"))}</span>{_escape(source_text)}</span></div></div>'
            '<div><ol class="asv-flow">' + "".join(flow) + '</ol>'
            f'<p class="asv-flow-note">{_escape(_t(lang, "근거 연결 순서 · 검증 완료를 뜻하지 않습니다", "Evidence connections · not validation completion"))}</p></div></div></section>')


def method_snapshot(title, criterion="", procedure="", source="", location="", lang="ko") -> str:
    """Show supplied source criterion/procedure without interpreting approval."""
    criterion_text = _plain(criterion) or _t(lang, "기준 확인 전", "Criterion to confirm")
    procedure_text = _plain(procedure) or _t(lang, "절차 확인 전", "Procedure to confirm")
    origin = " · ".join(filter(None, (_plain(source), _plain(location)))) or _t(lang, "원문 위치 확인 전", "Source location to confirm")
    return ('<section class="asv"><article class="asv-snapshot">'
            f'<h3 class="asv-snapshot-title">{_escape(title)}</h3><dl class="asv-method-fields">'
            f'<div><dt>{_escape(_t(lang, "원문 기준", "Source criterion"))}</dt><dd>{_escape(criterion_text)}</dd></div>'
            f'<div><dt>{_escape(_t(lang, "시험·조제 절차", "Procedure / preparation"))}</dt><dd>'
            f'<details class="asv-method-details"><summary>{_escape(_t(lang, "원문 절차 보기", "Source procedure") if _plain(procedure) else procedure_text)}</summary>'
            f'<div>{_escape(procedure_text)}</div></details></dd></div></dl>'
            f'<div class="asv-location">{_escape(origin)}</div></article></section>')


def compendial_map(testcards: list[dict], active=None, lang="ko", animate=True) -> str:
    """Read-only test cards. Native UI widgets own selection and durable state.

    Cards: {id, title, criterion?, source?, location?}. ``active`` is an ID or a
    zero-based index; choosing a card never gives it a completed/approved state.
    """
    if not testcards:
        return f'<section class="asv"><div class="asv-empty">{_escape(_t(lang, "원문을 연결하고 검토할 시험을 선택하세요.", "Connect a source and select tests to review."))}</div></section>'
    if type(active) is int:
        selected = active if 0 <= active < len(testcards) else None
    else:
        selected = next((i for i, card in enumerate(testcards) if active is not None and card.get("id") == active), None)
    cards = []
    for i, card in enumerate(testcards):
        title = card.get("title", card.get("name", card.get("label", "")))
        criterion = _plain(card.get("criterion")) or _t(lang, "원문 기준 확인 전", "Source criterion to confirm")
        origin = " · ".join(filter(None, (_plain(card.get("source")), _plain(card.get("location")))))
        cards.append(f'<li class="asv-card" aria-current="{"true" if i == selected else "false"}" style="--asv-delay:{min(i * 65, 390)}ms">'
                     f'<p class="asv-card-label">{_escape(title)}</p><p class="asv-card-criterion">{_escape(criterion)}</p>'
                     + (f'<span class="asv-card-source">{_escape(origin)}</span>' if origin else '') + '</li>')
    return (f'<section class="asv {"asv-animated" if animate else "asv-static"}"><div class="asv-map-heading">'
            f'<h3>{_escape(_t(lang, "시험별 설정", "Test setup"))}</h3><small>{_escape(_t(lang, "강조 = 선택한 시험", "Highlight = selected test"))}</small></div>'
            '<ul class="asv-grid">' + "".join(cards) + '</ul>'
            f'<p class="asv-map-note">{_escape(_t(lang, "약전 원문과 적용 범위를 확인하며 설정합니다.", "Set up against the source and its applicable scope."))}</p></section>')


def parameter_tiles(metrics: list[dict], lang="ko", title=None, animate=True) -> str:
    """Emphasize supplied source settings, ordinarily four to six metrics.

    Metrics are {label, value, detail?}. No numbers, units, calculations or
    completion states are inferred. Empty strings and zero remain distinct;
    None is explicitly displayed as unreported. Long values wrap in full.
    """
    if not metrics:
        return f'<section class="asv"><div class="asv-empty">{_escape(_t(lang, "표시할 약전 설정값이 없습니다.", "No compendial settings supplied."))}</div></section>'
    heading = _plain(title) or _t(lang, "약전 기본 설정", "Compendial source settings")
    tiles = []
    for i, metric in enumerate(metrics):
        value = metric.get("value")
        kind = "not_reported" if value is None else "blank" if value == "" else "reported"
        aria = ' aria-label="' + _escape(_t(lang, "공란", "Blank")) + '"' if value == "" else ""
        display = ('<span class="asv-parameter-missing">' + _escape(_t(lang, "미기재", "Not reported")) + '</span>') if value is None else _escape(value)
        detail = _plain(metric.get("detail"))
        tiles.append(f'<div class="asv-parameter" style="--asv-delay:{min(i * 60, 300)}ms"><dt>{_escape(metric.get("label"))}</dt><dd>'
                     f'<strong class="asv-parameter-value" data-value-kind="{kind}"{aria}>{display}</strong>'
                     + (f'<span class="asv-parameter-detail">{_escape(detail)}</span>' if detail else '') + '</dd></div>')
    return (f'<section class="asv asv-parameter-wrap {"asv-animated" if animate else "asv-static"}">'
            f'<div class="asv-map-heading"><h3>{_escape(heading)}</h3><small>{_escape(_t(lang, "약전 원문 기준", "Source settings"))}</small></div>'
            '<dl class="asv-parameters">' + "".join(tiles) + '</dl>'
            f'<p class="asv-map-note">{_escape(_t(lang, "실제 조제·검증 기록과 구분합니다.", "Separate from executed preparation and verification records."))}</p></section>')
