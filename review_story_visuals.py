"""Local, finite-motion evidence diagrams for ``st.html``.

SVGs are generated in code and embedded as data images: Streamlit's HTML
sanitizer removes inline SVG on some supported versions. Values are displayed
as supplied; these helpers never calculate, interpolate, or adjudicate them.
"""
from __future__ import annotations

from base64 import b64encode
from hashlib import sha256
from html import escape
import unicodedata

__all__ = ["theme_css", "evidence_flow", "comparison_graph", "preparation_flow", "coverage_timeline"]

_STYLE = """
<style>
.rs-story {--rs-ink:#173d46;--rs-muted:#5b747c;--rs-line:#dce8e3;--rs-teal:#168a7b;--rs-amber:#986a29;color:var(--rs-ink);font-family:inherit;margin:0 0 18px;}
.rs-story * {box-sizing:border-box;}
.rs-story .rs-panel {padding:22px 24px;border:1px solid var(--rs-line);border-radius:18px;background:#fff;box-shadow:0 7px 24px #183b4807;}
.rs-story .rs-heading {margin:0 0 5px;font-size:1.15rem;line-height:1.5;font-weight:700;letter-spacing:-.025em;color:var(--rs-ink);word-break:keep-all;}
.rs-story .rs-kicker {margin:0 0 8px;font-size:.72rem;letter-spacing:.09em;font-weight:700;color:#187873;}
.rs-story .rs-note {margin:12px 0 0;color:var(--rs-muted);font-size:.86rem;line-height:1.7;overflow-wrap:anywhere;}
.rs-story .rs-canvas {display:block;width:100%;height:266px;object-fit:contain;}
.rs-story .rs-mobile-canvas {display:none;}
.rs-story .rs-tall-canvas {height:auto;max-width:470px;margin:auto;}
.rs-story.rs-compact {margin-bottom:6px;}
.rs-story.rs-compact .rs-panel {padding:10px;border-radius:13px;box-shadow:0 3px 12px #183b4805;}
.rs-story.rs-compact .rs-canvas {height:96px;}
.rs-story .rs-compact-scroll {height:96px;overflow-x:auto;overflow-y:hidden;overscroll-behavior-inline:contain;scrollbar-width:thin;border-radius:7px;}
.rs-story .rs-compact-scroll:focus-visible {outline:3px solid #168b82;outline-offset:2px;}
.rs-story .rs-legend {display:flex;flex-wrap:wrap;gap:9px 18px;margin-top:7px;color:#506b78;font-size:.78rem;line-height:1.6;}
.rs-story .rs-legend span {display:inline-flex;align-items:center;gap:7px;}
.rs-story .rs-legend i {display:inline-block;width:9px;height:9px;border:1px solid #b57d25;border-radius:50%;background:#fff1d8;}
.rs-story .rs-legend .rs-selected {background:#17394d;border-color:#17394d;}
.rs-story .rs-legend .rs-link {width:22px;height:2px;border:0;border-radius:0;background:#3a928e;}
.rs-story .rs-compare {display:grid;grid-template-columns:minmax(0,1fr) 52px minmax(0,1fr);gap:15px;align-items:stretch;}
.rs-story .rs-value-card {position:relative;min-height:150px;min-width:0;padding:21px 23px;border:1px solid #cfe4db;border-top:3px solid #168a7b;border-radius:15px;background:linear-gradient(145deg,#f0f8f4,#fff);}
.rs-story .rs-value-card:nth-of-type(2) {background:linear-gradient(145deg,#f5f2fa,#fff);border-color:#e0dbea;border-top-color:#8878b6;}
.rs-story .rs-value-label {font-size:.94rem;font-weight:650;line-height:1.5;color:#385969;overflow-wrap:anywhere;}
.rs-story .rs-value {margin-top:13px;font-size:clamp(1.85rem,3vw,2.8rem);line-height:1.25;font-weight:750;letter-spacing:-.035em;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;}
.rs-story .rs-unit {margin-top:4px;font-size:.87rem;color:#506b78;overflow-wrap:anywhere;}
.rs-story .rs-compare-icon {display:block;width:44px;height:44px;align-self:center;justify-self:center;}
.rs-story .rs-result {padding:17px 20px;border:1px solid #bfded8;border-radius:12px;background:#eef8f4;overflow-wrap:anywhere;}
.rs-story .rs-result small {display:block;color:#466e70;font-size:.8rem;margin-bottom:5px;}
.rs-story .rs-result strong {display:block;font-size:1.27rem;line-height:1.6;color:#175c58;font-weight:700;}
.rs-story.rs-preparation .rs-panel {padding:16px 18px;}
.rs-story .rs-prep-steps {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:18px;list-style:none;padding:0!important;margin:12px 0!important;}
.rs-story .rs-prep-step {position:relative;min-width:0;min-height:110px;margin:0;padding:12px;border:1px solid #cedfe4;border-radius:11px;background:#f8fbfc;}
.rs-story .rs-prep-label {display:flex;align-items:baseline;gap:7px;font-size:.8rem;line-height:1.4;font-weight:650;color:#426171;overflow-wrap:anywhere;}
.rs-story .rs-prep-number {flex:none;font-size:.62rem;letter-spacing:.025em;color:#78929b;font-weight:600;}
.rs-story .rs-prep-value {min-height:1.3em;margin:10px 0 7px;font-size:1.65rem;line-height:1.25;font-weight:750;color:#173d46;letter-spacing:-.035em;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;white-space:pre-wrap;}
.rs-story .rs-prep-detail {font-size:.72rem;line-height:1.5;color:#567381;overflow-wrap:anywhere;white-space:pre-wrap;}
.rs-story .rs-prep-step:not(:last-child)::after {content:"";position:absolute;left:calc(100% + 1px);top:50%;width:17px;height:2px;background:#56a09a;transform:scaleX(1);transform-origin:left;}
.rs-story .rs-prep-step:nth-child(4n)::after {display:none;}
.rs-story.rs-preparation .rs-result {display:flex;align-items:baseline;flex-wrap:wrap;gap:5px 14px;padding:10px 14px;}
.rs-story.rs-preparation .rs-result small {margin:0;font-size:.72rem;line-height:1.4;}
.rs-story.rs-preparation .rs-result strong {font-size:1.2rem;line-height:1.45;}
.rs-story.rs-preparation .rs-note {margin-top:8px;font-size:.72rem;line-height:1.5;}
.rs-story .rs-timeline {display:grid;grid-template-columns:repeat(var(--rs-count),minmax(0,1fr));gap:13px;list-style:none;padding:0!important;margin:23px 0 0!important;}
.rs-story .rs-time {position:relative;min-width:0;min-height:158px;margin:0;padding:15px 13px 14px;border:1px solid #d8e5e8;border-radius:12px;background:#f9fbfc;}
.rs-story .rs-time-mark {display:block;width:26px;height:26px;margin-bottom:10px;}
.rs-story .rs-time-label {font-weight:700;font-size:1rem;color:#294f61;overflow-wrap:anywhere;}
.rs-story .rs-time-value {font-size:1.45rem;font-weight:650;line-height:1.5;margin-top:5px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;}
.rs-story .rs-badge {display:inline-block;padding:3px 8px;margin-top:7px;border:1px solid #e4c995;border-radius:20px;background:#fff4df;color:#81530e;font-size:.72rem;font-weight:650;line-height:1.5;overflow-wrap:anywhere;}
.rs-story .rs-badge[data-tone="reported"] {border-color:#b8dcd4;background:#e8f5ef;color:#25695f;}
.rs-story .rs-badge[data-tone="neutral"] {border-color:#d6e0e8;background:#edf2f7;color:#476275;}
.rs-story .rs-badge[data-tone="conflict"] {border-color:#e9c39e;background:#fff1e5;color:#8b4b16;}
.rs-story .rs-empty {padding:24px;border:1px dashed #c3d6dd;border-radius:13px;color:#55717e;font-size:.95rem;line-height:1.7;}
@keyframes rs-story-enter {from {opacity:0;transform:translateY(7px);}to {opacity:1;transform:translateY(0);}}
@keyframes rs-prep-connect {from {transform:scaleX(0);}to {transform:scaleX(1);}}
@media(prefers-reduced-motion:no-preference) {
 .rs-story.rs-animated .rs-value-card,.rs-story.rs-animated .rs-time {animation:rs-story-enter 380ms ease-out var(--rs-delay,0ms) 1 backwards;}
 .rs-story .rs-value-card {transition:border-color 160ms ease,box-shadow 160ms ease;}
 .rs-story .rs-value-card:hover {border-color:#8cbdb7;box-shadow:0 5px 14px #17394d08;}
 .rs-story.rs-animated .rs-prep-step {animation:rs-story-enter 320ms ease-out var(--rs-delay,0ms) 1 backwards;}
 .rs-story.rs-animated .rs-prep-step::after {animation:rs-prep-connect 450ms ease-out var(--rs-link-delay,0ms) 1 backwards;}
}
@media(max-width:720px) {
 .rs-story .rs-panel {padding:18px 15px;}
 .rs-story .rs-desktop-canvas {display:none;}
 .rs-story .rs-mobile-canvas {display:block;height:auto;max-width:470px;margin:auto;}
 .rs-story .rs-compare {grid-template-columns:1fr;gap:9px;}
 .rs-story .rs-value-card {min-height:125px;padding:18px;}
 .rs-story .rs-compare-icon {width:30px;height:30px;transform:rotate(90deg);}
 .rs-story .rs-value {font-size:2rem;}
 .rs-story .rs-timeline {grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;}
 .rs-story .rs-time {min-height:155px;}
 .rs-story .rs-heading {font-size:1.06rem;}
 .rs-story .rs-prep-steps {grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 18px;}
 .rs-story .rs-prep-step:nth-child(2n)::after {display:none;}
}
@media(prefers-reduced-motion:reduce) {
 .rs-story.rs-animated .rs-value-card,.rs-story.rs-animated .rs-time {animation:none!important;}
 .rs-story .rs-value-card,.rs-story .rs-value-card:hover {transition:none!important;transform:none!important;}
 .rs-story.rs-animated .rs-prep-step,.rs-story.rs-animated .rs-prep-step::after {animation:none!important;transform:none!important;}
}
</style>
"""

_SVG_STYLE = """
text {font-family:Arial,'Noto Sans KR','Apple SD Gothic Neo','Malgun Gothic',sans-serif;}
.rs-edge {stroke:#42938d;stroke-width:2;fill:none;stroke-linecap:round;stroke-dasharray:100;stroke-dashoffset:0;}
.rs-signal {fill:#0a827b;opacity:0;offset-rotate:0deg;}
@keyframes rs-edge-draw {from {stroke-dashoffset:100;}to {stroke-dashoffset:0;}}
@keyframes rs-edge-signal {0% {opacity:0;offset-distance:0%;}12% {opacity:1;}85% {opacity:1;}100% {opacity:0;offset-distance:100%;}}
@keyframes rs-node-enter {from {opacity:.35;}to {opacity:1;}}
@media(prefers-reduced-motion:no-preference) {
 .rs-animated .rs-edge {animation:rs-edge-draw 520ms ease-out var(--delay,0ms) 1 backwards;}
 .rs-animated .rs-signal {animation:rs-edge-signal 520ms linear var(--delay,0ms) 1 both;}
 .rs-animated .rs-node {animation:rs-node-enter 360ms ease-out var(--node-delay,0ms) 1 backwards;}
}
@media(prefers-reduced-motion:reduce) {
 .rs-animated .rs-edge,.rs-animated .rs-signal,.rs-animated .rs-node {animation:none!important;}
 .rs-signal {display:none!important;}
 .rs-edge {stroke-dashoffset:0!important;}
}
"""

_STATUSES = {
    "pending": ("확인 전", "pending"), "unconfirmed": ("확인 전", "pending"),
    "unresolved": ("미해결", "pending"), "missing": ("미기재", "pending"),
    "not_reported": ("미기재", "pending"), "blank": ("공란", "pending"),
    "planned": ("계획", "pending"), "not_tested": ("시험 미확인", "pending"),
    "reported": ("원문 기재", "reported"), "observed": ("원문 기재", "reported"),
    "numeric_reported": ("숫자 기재", "reported"), "confirmed": ("확인됨", "reported"),
    "verified": ("확인됨", "reported"), "hypothesis": ("가설", "neutral"),
    "source": ("원문", "neutral"), "calculated": ("명목 계산", "neutral"),
    "review": ("검토 중", "neutral"), "conflict": ("충돌", "conflict"),
    "dash_unspecified": ("대시 · 의미 미정", "pending"),
}


def _text(value: object, fallback: str = "") -> str:
    return fallback if value is None else str(value)


def _esc(value: object, fallback: str = "") -> str:
    # XML-invalid control/surrogate characters must not break the SVG image.
    text = "".join(c if c in "\t\n\r" or 0x20 <= ord(c) <= 0xD7FF
                   or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF
                   else "\ufffd" for c in _text(value, fallback))
    return escape(text, quote=True)


def _status(value: object) -> tuple[str, str]:
    raw = _text(value).strip()
    return _STATUSES.get(raw.lower(), (raw or "확인 전", "pending"))


def _wrapped(value: object, units: int, limit: int) -> list[str]:
    """Fit SVG lines; full unshortened copy is retained in the image alt text."""
    raw = " ".join(_text(value).split())
    if not raw:
        return []
    lines, current, width = [], "", 0
    for char in raw:
        size = 2 if unicodedata.east_asian_width(char) in "WF" else 1
        if current and width + size > units:
            lines.append(current.strip())
            current, width = "", 0
        current += char
        width += size
    if current:
        lines.append(current.strip())
    if len(lines) > limit:
        lines = lines[:limit]
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def _svg_text(value: object, x: float, y: float, *, size: int, color: str,
              units: int, lines: int, weight: int = 400, gap: int = 23) -> str:
    return "".join(f'<text x="{x:g}" y="{y + i * gap:g}" font-size="{size}" '
                   f'font-weight="{weight}" fill="{color}">{_esc(line)}</text>'
                   for i, line in enumerate(_wrapped(value, units, lines)))


def _image(svg: str, alt: str, css_class: str) -> str:
    uri = "data:image/svg+xml;base64," + b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img class="{css_class}" src="{uri}" alt="{_esc(alt)}" decoding="sync" />'


def _icon(kind: str, color: str = "#087f7b") -> str:
    # All paths and colors here are internal constants, never supplied markup.
    paths = {
        "compare": '<path d="M7 14h28m-6-6 6 6-6 6M35 29H7m6-6-6 6 6 6"/>',
        "reported": '<circle cx="21" cy="21" r="11"/><path d="M16 21h10"/>',
        "pending": '<circle cx="21" cy="21" r="11" stroke-dasharray="3 4"/>',
        "conflict": '<path d="m21 8 14 25H7L21 8Z"/><path d="M21 17v7m0 4v1"/>',
    }
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 42 42">'
            f'<g fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" '
            f'stroke-linejoin="round">{paths.get(kind, paths["pending"])}</g></svg>')


def theme_css() -> str:
    """Scoped HTML/CSS; call once before the diagrams on a Streamlit page."""
    return _STYLE


def _flow_svg(nodes: list[dict], active: int | None, animate: bool,
              vertical: bool, replay_key: str = "", statuses: bool = True) -> str:
    n = len(nodes)
    width = 400 if vertical else 1160
    height = 34 + n * 184 if vertical else 268
    card_w = 344 if vertical else (1120 - 38 * (n - 1)) / n
    card_h = 152 if vertical else 202
    positions = [(28, 16 + i * 184) if vertical else (20 + i * (card_w + 38), 25) for i in range(n)]
    body = []
    # Total connector sequence stays within 2.6 seconds, even for longer input.
    spacing = min(560, 2050 / max(1, n - 1))
    for i in range(n - 1):
        x, y = positions[i]
        nx, ny = positions[i + 1]
        if vertical:
            path = f'M {x + card_w / 2:g} {y + card_h:g} L {x + card_w / 2:g} {ny:g}'
        else:
            path = f'M {x + card_w:g} {y + card_h / 2:g} L {nx:g} {ny + card_h / 2:g}'
        delay = round(80 + i * spacing)
        body.append(f'<path class="rs-edge" d="{path}" pathLength="100" style="--delay:{delay}ms"/>'
                    f'<circle class="rs-signal" r="4" style="--delay:{delay}ms;offset-path:path(\'{path}\')"/>')
    for i, (node, (x, y)) in enumerate(zip(nodes, positions)):
        selected = i == active
        fill, stroke = ("#17394d", "#0c8d87") if selected else ("#ffffff", "#cedfe4")
        ink, muted = ("#ffffff", "#d4e7ec") if selected else ("#17394d", "#506b78")
        label, detail = _text(node.get("label")), _text(node.get("detail"))
        status, tone = _status(node.get("status"))
        body.append(f'<g class="rs-node" style="--node-delay:{min(i * 110, 550)}ms">'
                    f'<rect x="{x:g}" y="{y + 3:g}" width="{card_w:g}" height="{card_h:g}" rx="16" fill="#17394d" opacity=".04"/>'
                    f'<rect x="{x:g}" y="{y:g}" width="{card_w:g}" height="{card_h:g}" rx="16" fill="{fill}" stroke="{stroke}" stroke-width="{3 if selected else 1.2}"/>'
                    f'<circle cx="{x + 25:g}" cy="{y + 27:g}" r="12" fill="{"#326175" if selected else "#e9f3f2"}"/>'
                    f'<text x="{x + 25:g}" y="{y + 31:g}" text-anchor="middle" fill="{ink if selected else "#29766d"}" font-size="12" font-weight="700">{i + 1}</text>')
        if statuses:
            badge_w = min(card_w - 65, max(58, len(status) * 12 + 13))
            badge_fill, badge_ink = ("#e7f5ef", "#24695f") if tone == "reported" else ("#fff0d4", "#805009") if tone in ("pending", "conflict") else ("#e9f0f6", "#415e70")
            body.append(f'<rect x="{x + card_w - badge_w - 13:g}" y="{y + 16:g}" width="{badge_w:g}" height="22" rx="11" fill="{badge_fill}"/>'
                        f'<text x="{x + card_w - badge_w / 2 - 13:g}" y="{y + 31:g}" text-anchor="middle" font-size="11" fill="{badge_ink}">{_esc("".join(_wrapped(status, int(badge_w / 6), 1)))}</text>')
        label_y, detail_y = (y + 68, y + 104) if vertical else (y + 80, y + 139)
        units = max(12, int((card_w - 34) / 10))
        body.append(_svg_text(label, x + 17, label_y, size=21, color=ink, units=units, lines=1 if vertical else 2, weight=700))
        body.append(_svg_text(detail, x + 17, detail_y, size=15, color=muted, units=int((card_w - 34) / 7.5), lines=2 if vertical else 3, gap=21))
        body.append('</g>')
        if selected and not vertical:
            body.append(f'<text x="{x + card_w / 2:g}" y="251" text-anchor="middle" font-size="12" font-weight="700" fill="#087a75">현재 선택 단계</text>')
    token = sha256(_text(replay_key).encode("utf-8", errors="replace")).hexdigest()[:16]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'class="{"rs-animated" if animate else "rs-static"}" data-replay="{token}">'
            f'<style>{_SVG_STYLE}</style><rect width="100%" height="100%" fill="#ffffff"/>'
            + "".join(body) + '</svg>')


def _flow_images(nodes: list[dict], active: int | None, animate: bool,
                 replay_key: str = "", statuses: bool = True) -> str:
    alt = " → ".join(f'{i + 1}. {_text(x.get("label"))}: {_text(x.get("detail"))}'
                     + (f' [{_status(x.get("status"))[0]}]' if statuses else "")
                     + (" (현재 선택 단계)" if i == active else "") for i, x in enumerate(nodes))
    if len(nodes) > 5:
        return _image(_flow_svg(nodes, active, animate, True, replay_key, statuses), alt, "rs-canvas rs-tall-canvas")
    return (_image(_flow_svg(nodes, active, animate, False, replay_key, statuses), alt, "rs-canvas rs-desktop-canvas")
            + _image(_flow_svg(nodes, active, animate, True, replay_key, statuses), alt, "rs-canvas rs-mobile-canvas"))


def _compact_flow(nodes: list[dict], active: int, animate: bool, replay_key: str) -> str:
    """Short, horizontally scrollable route with full copy retained in alt."""
    n = len(nodes)
    width = max(928, 32 + n * 155 + (n - 1) * 28)
    card_w = (width - 32 - (n - 1) * 28) / n
    positions = [16 + i * (card_w + 28) for i in range(n)]
    body = []
    spacing = min(560, 2050 / max(1, n - 1))
    for i in range(n - 1):
        path = f'M {positions[i] + card_w:g} 50 L {positions[i + 1]:g} 50'
        delay = round(80 + i * spacing)
        body.append(f'<path class="rs-edge" d="{path}" pathLength="100" style="--delay:{delay}ms"/>'
                    f'<circle class="rs-signal" r="3.5" style="--delay:{delay}ms;offset-path:path(\'{path}\')"/>')
    for i, (node, x) in enumerate(zip(nodes, positions)):
        selected = i == active
        fill, stroke, ink = ("#17394d", "#0c8d87", "#ffffff") if selected else ("#ffffff", "#cedfe4", "#17394d")
        label, tone = _status(node.get("status"))
        badge_fill, badge_ink = ("#e7f5ef", "#24695f") if tone == "reported" else ("#fff0d4", "#805009") if tone in ("pending", "conflict") else ("#e9f0f6", "#415e70")
        badge_w = min(card_w - 24, max(62, len(label) * 11 + 16))
        body.append(f'<g class="rs-node" style="--node-delay:{min(i * 110, 550)}ms">'
                    f'<rect x="{x:g}" y="9" width="{card_w:g}" height="81" rx="11" fill="{fill}" stroke="{stroke}" stroke-width="{2.5 if selected else 1.2}"/>'
                    f'<text x="{x + 12:g}" y="32" fill="{"#b9d9df" if selected else "#6d8994"}" font-size="10" font-weight="700">{i + 1:02}</text>')
        body.append(_svg_text(node.get("label"), x + 32, 32, size=18, color=ink,
                              units=max(10, int((card_w - 44) / 9)), lines=2, weight=700, gap=20))
        body.append(f'<rect x="{x + card_w - badge_w - 12:g}" y="65" width="{badge_w:g}" height="17" rx="8.5" fill="{badge_fill}"/>'
                    f'<text x="{x + card_w - badge_w / 2 - 12:g}" y="77" text-anchor="middle" font-size="10" fill="{badge_ink}">{_esc("".join(_wrapped(label, int(badge_w / 5.5), 1)))}</text></g>')
    token = sha256(_text(replay_key).encode("utf-8", errors="replace")).hexdigest()[:16]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 100" '
           f'class="{"rs-animated" if animate else "rs-static"}" data-replay="{token}">'
           f'<style>{_SVG_STYLE}</style><rect width="100%" height="100%" fill="#ffffff"/>' + "".join(body) + '</svg>')
    alt = "근거 경로 · 선택은 검증 완료가 아닙니다. " + " → ".join(
        f'{i + 1}. {_text(node.get("label"))}: {_text(node.get("detail"))} [{_status(node.get("status"))[0]}]'
        + (" (현재 선택 단계)" if i == active else "") for i, node in enumerate(nodes))
    return ('<div class="rs-compact-scroll" role="region" aria-label="근거 경로 · 가로 스크롤" tabindex="0">'
            f'<div style="min-width:{max(860, int(width * .9))}px">'
            + _image(svg, alt, "rs-canvas rs-compact-canvas") + '</div></div>')


def evidence_flow(nodes: list[dict], active: int = 0, animate: bool = True,
                  replay_key: str = "", compact: bool = False) -> str:
    """Show selected evidence stage; links denote investigation order, not proof.

    Pass a changed ``replay_key`` from a UI replay button to regenerate the SVG
    image. An earlier stage is never automatically marked complete.
    """
    if not nodes:
        return '<section class="rs-story"><div class="rs-empty">근거 흐름을 표시할 자료가 없습니다.</div></section>'
    try:
        selected = max(0, min(int(active), len(nodes) - 1))
    except (TypeError, ValueError, OverflowError):
        selected = 0
    if compact:
        return (f'<section class="rs-story rs-compact {"rs-animated" if animate else "rs-static"}"><div class="rs-panel">'
                + _compact_flow(nodes, selected, bool(animate), replay_key) + '</div></section>')
    content = _flow_images(nodes, selected, bool(animate), replay_key)
    return (f'<section class="rs-story {"rs-animated" if animate else "rs-static"}"><div class="rs-panel">'
            '<p class="rs-kicker">EVIDENCE → REVIEW</p><h3 class="rs-heading">근거에서 영향 범위까지</h3>'
            + content + '<div class="rs-legend"><span><i class="rs-selected"></i>선택 단계</span>'
            '<span><i></i>확인 전·미해결</span><span><i class="rs-link"></i>검토 연결</span></div>'
            '<p class="rs-note">연결선의 움직임은 검토 순서를 보여줍니다. 인과관계·검증 완료·배치 적합성을 뜻하지 않습니다.</p></div></section>')


def comparison_graph(left_label, left_value, right_label, right_value, unit="",
                     caption="", animate=True) -> str:
    """Display source values side by side, with no ratio or scale assumptions."""
    cards = []
    for i, (label, value) in enumerate(((left_label, left_value), (right_label, right_value))):
        cards.append(f'<div class="rs-value-card" style="--rs-delay:{i * 150}ms"><div class="rs-value-label">{_esc(label)}</div>'
                     f'<div class="rs-value">{_esc(value, "미기재")}</div><div class="rs-unit">{_esc(unit)}</div></div>')
    icon = _image(_icon("compare", "#64808c"), "원문값 병렬 비교", "rs-compare-icon")
    return (f'<section class="rs-story {"rs-animated" if animate else "rs-static"}"><div class="rs-panel">'
            '<h3 class="rs-heading">원문 값을 나란히 비교</h3><p class="rs-note" style="margin:0 0 17px">입력된 값 · 자동 환산이나 최종값 선택 없음</p>'
            f'<div class="rs-compare">{cards[0]}{icon}{cards[1]}</div>'
            f'<p class="rs-note">{_esc(caption)}</p></div></section>')


def preparation_flow(steps: list[dict], result: str, animate: bool = True) -> str:
    """Readable native cards; steps accept optional ``value`` beside label/detail.

    Zero, dash and empty strings retain their display roles. A missing value is
    not calculated from the detail, and no preparation or result is verified.
    """
    if not steps:
        return '<section class="rs-story"><div class="rs-empty">표시할 조제 단계가 없습니다. 입력 근거를 먼저 확인하세요.</div></section>'
    cards = []
    for i, step in enumerate(steps):
        value = step.get("value")
        kind = "not_reported" if value is None else "blank" if value == "" else "reported"
        aria = ' aria-label="값 미기재"' if value is None else ' aria-label="공란"' if value == "" else ""
        cards.append(f'<li class="rs-prep-step" style="--rs-delay:{min(i * 120, 600)}ms;--rs-link-delay:{min(100 + i * 500, 2100)}ms">'
                     f'<div class="rs-prep-label"><span class="rs-prep-number">{i + 1:02}</span><span>{_esc(step.get("label"))}</span></div>'
                     f'<div class="rs-prep-value" data-value-kind="{kind}"{aria}>{_esc(value)}</div>'
                     f'<div class="rs-prep-detail">{_esc(step.get("detail"))}</div></li>')
    return (f'<section class="rs-story rs-preparation {"rs-animated" if animate else "rs-static"}"><div class="rs-panel">'
            '<h3 class="rs-heading">조제 단계와 계산 기준</h3><ol class="rs-prep-steps">' + "".join(cards) + '</ol>'
            + f'<div class="rs-result"><small>제공된 계산 결과</small><strong>{_esc(result, "미기재")}</strong></div>'
            '<p class="rs-note">입력된 단계·명목 결과입니다. 실제 조제·순도/역가·시험법 적용은 별도 확인합니다.</p></div></section>')


def coverage_timeline(points: list[dict], animate: bool = True) -> str:
    """Discrete source coverage. Missing/future points never become numbers."""
    if not points:
        return '<section class="rs-story"><div class="rs-empty">표시할 시험 시점이 없습니다.</div></section>'
    cells = []
    for i, point in enumerate(points):
        label, tone = _status(point.get("status"))
        value = point.get("value")
        # Preserve supplied text such as '-' and zero; no interpolation/count-up.
        value_text = "미기재" if value is None or value == "" else _text(value)
        icon = "reported" if tone == "reported" else "conflict" if tone == "conflict" else "pending"
        color = "#277d73" if tone == "reported" else "#9a6b20"
        cells.append(f'<li class="rs-time" style="--rs-delay:{min(i * 100, 500)}ms">'
                     + _image(_icon(icon, color), "", "rs-time-mark")
                     + f'<div class="rs-time-label">{_esc(point.get("label"))}</div><div class="rs-time-value">{_esc(value_text)}</div>'
                     f'<span class="rs-badge" data-tone="{tone}">{_esc(label)}</span></li>')
    return (f'<section class="rs-story {"rs-animated" if animate else "rs-static"}"><div class="rs-panel">'
            '<h3 class="rs-heading">시점별 근거 범위</h3>'
            f'<ol class="rs-timeline" style="--rs-count:{min(len(points), 6)}">' + "".join(cells)
            + '</ol><p class="rs-note">각 칸은 원문에 기재된 시점과 값을 표시합니다. 값의 높이·간격으로 추세를 표현하지 않으며, 공란·대시·미래 시점을 보간하거나 예측하지 않습니다.</p></div></section>')
