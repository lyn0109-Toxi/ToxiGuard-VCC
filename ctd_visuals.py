"""Source-safe graphics for the CTD reading desk."""
from html import escape
import math


STYLE = """<style>
.ctd-hero{padding:26px 30px;border-radius:20px;background:linear-gradient(120deg,#14364a,#1b605e);color:#eefbf7;margin:8px 0 18px;overflow:hidden}
.ctd-eyebrow{color:#a9d9cf;font-size:.72rem;letter-spacing:.14em;margin-bottom:9px}
.ctd-hero h2{color:white!important;font-size:1.8rem!important;letter-spacing:-.045em;margin:0 0 9px;padding:0}
.ctd-hero p{color:#cde4e1;font-size:.91rem;margin:0;line-height:1.7}
.ctd-flow{display:flex;gap:8px;flex-wrap:wrap;margin-top:18px;color:#bde5d9;font-size:.78rem}
.ctd-flow span{padding:6px 12px;border:1px solid #72a89c66;border-radius:22px}
.ctd-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:12px 0 18px}
.ctd-card{padding:17px 19px;border:1px solid #d7e6e6;border-radius:13px;background:#fff;min-width:0}
.ctd-card dt{font-size:.75rem;color:#5b7680;margin:0 0 9px}.ctd-card dd{font-size:1.05rem;font-weight:650;color:#1a4856;margin:0;overflow-wrap:anywhere;line-height:1.55}
.ctd-card small{display:block;font-weight:400;color:#71868d;font-size:.7rem;margin-top:6px}
.ctd-stats{display:flex;gap:26px;flex-wrap:wrap;padding:14px 0;color:#496b75;font-size:.8rem}.ctd-stats b{font-size:1.3rem;color:#21665e;margin-right:5px}
.ctd-map{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px;margin:10px 0 18px}
.ctd-node{border:1px solid #dbe6e9;border-left:4px solid #d8aa5e;padding:12px;background:#fffcf5;border-radius:9px;color:#654e2d;font-size:.77rem;line-height:1.6}
.ctd-node.located{border-left-color:#489d8b;background:#edf8f3;color:#275e55}.ctd-node.out_of_scope{border-left-color:#c3cdd2;background:#f5f7f8;color:#788a91}
.ctd-node strong{display:block;font-size:.85rem}.ctd-node small{display:block;margin-top:4px;opacity:.9}
.ctd-evidence{padding:13px 17px;border-left:3px solid #54a997;background:#f0f8f5;border-radius:0 10px 10px 0;color:#294f58;font-size:.92rem;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.8;margin:8px 0}
.ctd-trace{color:#65818b;font-size:.72rem;margin:8px 0;overflow-wrap:anywhere}
.ctd-range{margin:13px 0;padding:20px;border:1px solid #d6e7e6;border-radius:14px;background:#f8fbfa}
.ctd-range-track{height:12px;border-radius:8px;background:#dce8eb;position:relative;margin:24px 9px 20px}
.ctd-range-band{position:absolute;height:100%;background:#b5ded1;border-radius:8px}
.ctd-range-pin{position:absolute;top:-5px;width:5px;height:22px;border-radius:3px;background:#176d62;transform:translateX(-50%)}
.ctd-range-pin.outside{background:#bb5b3e}.ctd-range-labels{display:flex;justify-content:space-between;gap:12px;font-size:.8rem;color:#526f77}
@keyframes ctd-in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
@keyframes ctd-band{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@media(prefers-reduced-motion:no-preference){.ctd-card,.ctd-evidence,.ctd-node{animation:ctd-in .35s ease-out both}.ctd-range-band{transform-origin:left;animation:ctd-band .5s ease-out both}}
@media(max-width:650px){.ctd-cards{grid-template-columns:repeat(2,minmax(0,1fr))}.ctd-hero{padding:22px}.ctd-hero h2{font-size:1.5rem!important}}
</style>"""


def identity_cards(identity: dict, lang: str = "ko") -> str:
    labels = (("product", "제품", "Product"), ("ingredient", "유효성분", "Active ingredient"),
              ("strength", "함량", "Strength"), ("dosage_form", "제형", "Dosage form"),
              ("manufacturer", "제조소·제조자", "Manufacturer"), ("route", "투여경로", "Route"))
    cards = []
    for key, ko, en in labels:
        values = list(dict.fromkeys(str(item.get("value", "")) for item in identity.get(key, []) if item.get("value")))
        value = " / ".join(values[:3]) if values else ("원문 확인 필요" if lang == "ko" else "Not identified")
        note = ("원문 표기 · 확인 전" if lang == "ko" else "Source wording · unconfirmed") if values else ("추정값을 넣지 않았습니다" if lang == "ko" else "No inferred value")
        if len(values) > 3:
            note += f" · +{len(values)-3}"
        cards.append(f'<div class="ctd-card"><dt>{escape(ko if lang == "ko" else en)}</dt><dd>{escape(value)}<small>{escape(note)}</small></dd></div>')
    return '<dl class="ctd-cards">' + "".join(cards) + '</dl>'


def checklist_map(rows: list[dict], lang: str = "ko") -> str:
    states = {"located": ("본문 식별", "Body located"), "partial": ("일부 근거 · 추가 확인", "Partial · review"),
              "not_identified": ("분석 범위에서 미식별", "Not identified in input"), "out_of_scope": ("검토 범위 밖", "Outside scope")}
    parts = []
    for row in rows:
        state = row.get("status", "not_identified")
        label = states.get(state, states["not_identified"])[lang != "ko"]
        title = row.get("title_ko" if lang == "ko" else "title_en", row.get("title", ""))
        parts.append(f'<div class="ctd-node {escape(state)}" role="listitem"><strong>{escape(str(row["code"]))}</strong>{escape(title)}<small>{escape(label)}</small></div>')
    return '<div class="ctd-map" role="list" aria-label="CTD section map">' + "".join(parts) + '</div>'


def metric_range(metric: dict, lang: str = "ko") -> str:
    """Plot only numeric comparisons already established by the metric parser."""
    if metric.get("comparison") not in {"within", "outside"}:
        return ""
    value, lower, upper = metric.get("value"), metric.get("lower"), metric.get("upper")
    numbers = [n for n in (value, lower, upper) if isinstance(n, (int, float)) and math.isfinite(n)]
    if value is None or not numbers:
        return ""
    lo, hi = min(numbers), max(numbers)
    pad = max((hi - lo) * .15, abs(hi) * .01, .01)
    lo, hi = lo - pad, hi + pad
    position = lambda n: max(0, min(100, 100 * (n-lo)/(hi-lo)))
    start = position(lower) if lower is not None else 0
    end = position(upper) if upper is not None else 100
    title = "원문 기준과 수치 대조" if lang == "ko" else "Numeric comparison with source criterion"
    result_label = "결과" if lang == "ko" else "Result"
    basis = {"dry": ("건조물 기준", "Dried basis"), "as_is": ("현물 기준", "As-is basis"),
             "anhydrous": ("무수물 기준", "Anhydrous basis"), "label": ("표시량 대비", "Label claim")}.get(metric.get("basis"), ("", ""))[lang != "ko"]
    unit = metric.get("unit", "")
    return (f'<figure class="ctd-range" aria-label="{escape(title)}"><strong>{escape(title)}</strong>'
            f'<div class="ctd-trace">{escape(str(unit))} · {escape(basis)}</div><div class="ctd-range-track">'
            f'<span class="ctd-range-band" style="left:{start:.3f}%;width:{end-start:.3f}%"></span>'
            f'<span class="ctd-range-pin {escape(metric["comparison"])}" style="left:{position(value):.3f}%"></span></div>'
            f'<div class="ctd-range-labels"><span>{escape(str(metric.get("criterion", "")))}</span>'
            f'<strong>{result_label}: {escape(str(metric.get("result", "")))}</strong></div></figure>')
