"""Source-safe graphics for the CTD reading desk."""
from html import escape
import math


STYLE = """<style>
.ctd-hero{padding:20px 0 18px;border-bottom:1px solid #d5e3e5;color:#193e49;margin:4px 0 18px}
.ctd-eyebrow{color:#216d67;font-size:.72rem;letter-spacing:.1em;margin-bottom:9px}
.ctd-hero h2{color:#193e49!important;font-size:1.65rem!important;letter-spacing:-.04em;margin:0 0 9px;padding:0}
.ctd-hero p{color:#526d76;font-size:.88rem;margin:0;line-height:1.7}
.ctd-flow{display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;color:#46656d;font-size:.76rem}
.ctd-flow span{padding:2px 0}
.ctd-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:12px 0 18px}
.ctd-card{padding:17px 19px;border:1px solid #d7e6e6;border-radius:13px;background:#fff;min-width:0}
.ctd-card dt{font-size:.75rem;color:#5b7680;margin:0 0 9px}.ctd-card dd{font-size:1.05rem;font-weight:650;color:#1a4856;margin:0;overflow-wrap:anywhere;line-height:1.55}
.ctd-card small{display:block;font-weight:400;color:#71868d;font-size:.7rem;margin-top:6px}
.ctd-card:nth-child(n+4){border-width:0 0 1px;border-radius:0;background:transparent;padding:12px 15px}
.ctd-card:nth-child(n+4) dd{font-size:.88rem;font-weight:500}.ctd-card small,.ctd-trace,.ctd-observation-point small,.ctd-digest-kicker,.ctd-overview-note,.ctd-fact small{color:#526d76!important}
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
.ctd-observation-series{display:grid;grid-template-columns:repeat(auto-fit,minmax(92px,1fr));gap:8px;margin:12px 0}.ctd-observation-point{min-width:0;padding:10px;overflow-wrap:anywhere;border:1px solid #d6e4e7;border-radius:11px;background:#f5fafb;line-height:1.7}.ctd-observation-point small{display:block;color:#6d8991;font-size:.7rem}.ctd-observation-point b{display:block;color:#315e6d;font-size:.9rem}.ctd-observation-point.missing{border-style:dashed;background:#faf8f1}.ctd-observation-bar{height:5px;background:#c0dadd;border-radius:4px;margin-top:10px}.ctd-observation-bar span{display:block;height:100%;border-radius:4px;background:#5d97a3}
.ctd-observation-point.selected{border-color:#24877c;box-shadow:inset 0 2px #24877c;background:#eef8f5}.ctd-observation-point.selected small{font-weight:650;color:#216b63!important}
.ctd-digest{border:1px solid #d3e4e5;border-radius:17px;background:linear-gradient(130deg,#fff,#f2f8f6);padding:23px 25px;margin:14px 0}
.ctd-digest-kicker{font-size:.71rem;color:#5e827e;letter-spacing:.08em;margin-bottom:8px}.ctd-digest h3{font-size:1.2rem!important;line-height:1.5;color:#214d58;margin:0 0 10px!important;padding:0!important}
.ctd-digest p{font-size:.92rem;color:#44656e;line-height:1.85;margin:5px 0 12px}.ctd-digest ul{padding-left:19px!important;color:#48666f;font-size:.86rem;line-height:1.9;margin-bottom:0}
.ctd-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:9px;margin:14px 0 8px}.ctd-fact{border:1px solid #dce9e8;border-radius:11px;background:#fff;padding:13px 15px;min-width:0}
.ctd-fact small{display:block;font-size:.71rem;color:#70868c;margin-bottom:6px}.ctd-fact strong{font-size:.95rem;color:#285c62;overflow-wrap:anywhere;line-height:1.6}
.ctd-topics{display:flex;flex-wrap:wrap;gap:7px;margin-top:15px}.ctd-topic{border:1px solid #ccdfdc;border-radius:20px;padding:5px 10px;font-size:.73rem;color:#46766f;background:#f3faf7}.ctd-topic b{margin-left:6px}
.ctd-lane{display:flex;list-style:none!important;gap:7px;padding:0!important;margin:14px 0!important;overflow-x:auto}.ctd-lane li{flex:1;min-width:84px;border:1px solid #dce7e9;padding:10px 12px;border-radius:10px;color:#68828a;font-size:.72rem;background:#fafcfc;line-height:1.6}.ctd-lane li[aria-current=step]{border-color:#64a99e;color:#1d655c;background:#e9f6ef}.ctd-lane b{display:block;font-size:.78rem;white-space:nowrap}
.ctd-data-board{display:grid;grid-template-columns:155px 1fr;gap:25px;align-items:center;padding:22px 25px;border:1px solid #d7e7e7;background:#fff;border-radius:17px;margin:14px 0 18px}
.ctd-donut{width:132px;height:132px;border-radius:50%;display:grid;place-items:center}.ctd-donut-inner{width:96px;height:96px;border-radius:50%;background:#fff;display:grid;place-content:center;text-align:center;color:#6a828a;font-size:.67rem}.ctd-donut-inner b{display:block;font-size:2rem;line-height:1.2;color:#224f59;font-weight:650}
.ctd-data-board h4{font-size:.96rem;color:#2b5560;margin:0 0 13px!important;padding:0!important}.ctd-legend{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}.ctd-legend-item{border-left:3px solid var(--tone);padding-left:10px;color:#6c8087;font-size:.72rem;line-height:1.7}.ctd-legend-item b{display:block;color:#335b64;font-size:1.35rem}
.ctd-overview-note{font-size:.72rem!important;color:#73878e!important;line-height:1.7!important;margin:14px 0 0!important}
.ctd-action-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:14px 0}.ctd-action{border:1px solid #e5dfd0;border-radius:13px;padding:17px;background:#fffcf5;color:#6d5a35}.ctd-action strong{display:block;font-size:1.55rem;line-height:1.4}.ctd-action p{font-size:.78rem;margin:5px 0;line-height:1.7}
@keyframes ctd-in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
@keyframes ctd-band{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@media(prefers-reduced-motion:no-preference){.ctd-digest,.ctd-evidence{animation:ctd-in .28s ease-out both}.ctd-range-band,.ctd-observation-bar span{transform-origin:left;animation:ctd-band .38s ease-out both}.ctd-observation-point.selected{animation:ctd-in .28s ease-out both}}
@media(max-width:650px){.ctd-cards{grid-template-columns:repeat(2,minmax(0,1fr))}.ctd-hero{padding:18px 0}.ctd-hero h2{font-size:1.5rem!important}.ctd-data-board{grid-template-columns:1fr;gap:14px}.ctd-donut{margin:auto}.ctd-digest{padding:20px}.ctd-legend{gap:9px}}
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


def observation_timeline(rows: list[dict], selected: dict, lang: str = "ko") -> str:
    """Keep raw time-point values and blanks in one explicit table series."""
    if selected.get("record_kind") != "timepoint_observation":
        return ""
    reference = selected.get("source_ref", {})
    table = reference.get("table")
    if table is None:
        return ""
    fields = ("document_id", "test", "batch", "entity", "analyte", "method", "basis")
    candidates = [row for row in rows if row.get("record_kind") == "timepoint_observation"
                  and all((row.get(field) or "") == (selected.get(field) or "") for field in fields)
                  and all(row.get("source_ref", {}).get(field) == reference.get(field) for field in ("format", "part", "sheet", "page", "table"))]
    # A blank is a missing observation, not a declared measurement unit. It can
    # share a navigation context only when the rest of that source series has a
    # single explicit unit. Its source unit remains blank and is never plotted.
    known_units = {row.get("unit") for row in candidates if row.get("unit")}
    selected_unit = selected.get("unit") or ""
    selected_missing = selected.get("result") is None or not str(selected.get("result", "")).strip()
    effective_unit = next(iter(known_units)) if selected_missing and not selected_unit and len(known_units) == 1 else selected_unit
    series = []
    for row in candidates:
        unit = row.get("unit") or ""
        missing = row.get("result") is None or not str(row.get("result", "")).strip()
        if unit == effective_unit:
            if not unit and missing and len(known_units) == 1:
                continue
            series.append(row)
        elif effective_unit and not unit and missing and known_units == {effective_unit}:
            series.append(row)
    if not 2 <= len(series) <= 24:
        return ""
    numeric = [row for row in series if isinstance(row.get("value"), (int,float)) and math.isfinite(row["value"]) and row.get("unit")]
    units = {row["unit"] for row in numeric}
    bases = {row.get("basis", "unspecified") for row in numeric}
    maximum = max([row["value"] for row in numeric] or [0])
    can_scale = len(units) == 1 and len(bases) == 1 and "ambiguous" not in bases and maximum > 0 and all(row["value"] >= 0 for row in numeric)
    points = []
    for row in series:
        missing = row.get("result") is None or not str(row.get("result", "")).strip()
        raw = ("미기재" if lang == "ko" else "Not reported") if missing else row.get("result")
        bar = ""
        if can_scale and row in numeric:
            width = 100 * row["value"] / maximum
            bar = f'<div class="ctd-observation-bar"><span style="width:{width:.4f}%"></span></div>'
        active = " selected" if row is selected or row == selected else ""
        points.append(f'<div class="ctd-observation-point {"missing" if missing else ""}{active}"><small>{escape(str(row.get("timepoint", "")))}</small><b>{escape(str(raw))}</b>{bar}</div>')
    title = "같은 표·배치·항목의 기재값" if lang == "ko" else "Reported values in the same table, batch and test"
    note = ("막대 길이는 같은 단위의 기재값을 상대 비교합니다. 미기재는 보간하지 않으며, 규격 적합·안정성 결론을 뜻하지 않습니다." if lang == "ko" else
            "Bars compare stated values with matching units. Missing values are not interpolated; no specification or stability conclusion is made.")
    if any(row.get("verification_required") is True or row.get("source_verification") == "ocr_unverified"
           or row.get("source_ref", {}).get("ocr") is True for row in series):
        title = "스캔 인식값 · 원문 대조 필요" if lang == "ko" else "OCR values · source verification required"
        note = ("자동 인식한 숫자·단위·표 연결을 원문에서 확인하세요. 막대는 기재값의 상대 크기이며 수치 적합성 판정이 아닙니다." if lang == "ko" else
                "Verify OCR numbers, units and table alignment against the source. Bars show relative stated values, not numeric conformity.")
    return '<div class="ctd-range"><strong>'+title+'</strong><div class="ctd-observation-series">'+''.join(points)+'</div><small>'+note+'</small></div>'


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
    title = "기준 대비 결과" if lang == "ko" else "Result against criterion"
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


def section_summary(digest: dict, lang: str = "ko") -> str:
    """Render generated summary fields; source paragraphs never enter this view."""
    kicker = "섹션 인사이트" if lang == "ko" else "SECTION INSIGHTS"
    items = ''.join(f'<li>{escape(str(point))}</li>' for point in digest.get("points", [])[:4])
    facts = ''.join(f'<div class="ctd-fact"><small>{escape(str(fact.get("label", "")))}</small><strong>{escape(str(fact.get("value", "")))}</strong></div>'
                    for fact in digest.get("facts", [])[:6])
    topics = ''.join(f'<span class="ctd-topic">{escape(str(topic.get("label", "")))}<b>{int(topic.get("count", 0))}</b></span>'
                     for topic in digest.get("topics", [])[:6])
    topic_note = ("주제별 숫자는 관련 표현이 식별된 줄 수입니다." if lang == "ko" else "Topic counts show lines containing related expressions.") if topics else ""
    return (f'<article class="ctd-digest"><div class="ctd-digest-kicker">{kicker} · {escape(str(digest.get("status_label", "")))}</div>'
            f'<h3>{escape(str(digest.get("title", "")))}</h3><p>{escape(str(digest.get("overview", "")))}</p>'
            f'<div class="ctd-facts">{facts}</div><ul>{items}</ul><div class="ctd-topics">{topics}</div><p class="ctd-overview-note">{topic_note}</p></article>')


def section_lane(sections: list[dict], selected_id: str, lang: str = "ko") -> str:
    index = next((i for i, section in enumerate(sections) if section["id"] == selected_id), 0)
    start = max(0, index - 3)
    window = sections[start:start+7]
    parts = []
    for position, section in enumerate(window, start+1):
        active = ' aria-current="step"' if section["id"] == selected_id else ''
        code = section.get("code") or ("기본 정보" if lang == "ko" else "Overview")
        parts.append(f'<li{active}>{position:02d}<b>{escape(str(code))}</b></li>')
    label = "문서 안의 섹션 순서" if lang == "ko" else "Section order in document"
    return f'<ol class="ctd-lane" aria-label="{label}">' + ''.join(parts) + '</ol>'


def results_overview(metrics: list[dict], lang: str = "ko") -> str:
    counts = [sum(metric.get("comparison") == status for metric in metrics) for status in ("within", "outside", "unassessed")]
    colors = ["#62aa98", "#ce805d", "#cad8df"]
    labels = ("범위 안", "우선 확인", "대조 보류") if lang == "ko" else ("Within range", "Review first", "Pending")
    denominator = sum(counts) or 1
    stop = 0
    gradients = []
    for color, count in zip(colors, counts):
        end = stop + count * 100 / denominator
        gradients.append(f'{color} {stop:.3f}% {end:.3f}%')
        stop = end
    legend = ''.join(f'<div class="ctd-legend-item" style="--tone:{color}"><b>{count}</b>{label}</div>' for count, label, color in zip(counts, labels, colors))
    total_label = "표에서 읽은 결과" if lang == "ko" else "Table results"
    title = "기준·결과 한눈에 보기" if lang == "ko" else "Criteria and results at a glance"
    note = "추출한 표 결과의 건수입니다. 범위 안·밖은 단위와 환산 기준을 확인해 대조했으며, 비교 조건이나 결과 형태를 확인할 항목은 보류합니다." if lang == "ko" else "Counts cover extracted table results. Within/outside comparisons require matching units and basis; results needing condition or result-form checks remain pending."
    return (f'<figure class="ctd-data-board" aria-label="{title}"><div class="ctd-donut" style="background:conic-gradient({",".join(gradients)})">'
            f'<div class="ctd-donut-inner"><b>{sum(counts)}</b>{total_label}</div></div><div><h4>{title}</h4><div class="ctd-legend">{legend}</div><p class="ctd-overview-note">{note}</p></div></figure>')


def risk_overview(risks: list[dict], lang: str = "ko") -> str:
    counts = [sum(str(risk.get("id", "")).startswith(prefix) for risk in risks) for prefix in ("reported_gap_", "identity_", "extraction_", "coverage_")]
    labels = ("미제출·후속 제출 언급", "식별 정보 대조", "추출 범위 확인", "미식별·부분 확인 항목") if lang == "ko" else ("Mentions of missing / forthcoming evidence", "Identity discrepancies", "Extraction scope checks", "Unidentified / partial checks")
    notes = ("원문에서 확인된 표현", "제품·성분·함량 적용 범위", "나머지 파일·OCR 점검", "선택 범위의 구조 체크항목") if lang == "ko" else ("Statements located in source", "Product, ingredient and strength context", "Remaining files and OCR", "Checklist entries in selected scope")
    return '<div class="ctd-action-grid">' + ''.join(f'<article class="ctd-action"><strong>{count}</strong><p>{label}</p><p>{note}</p></article>' for count, label, note in zip(counts, labels, notes)) + '</div>'


def similarity_factor_overview(records: list[dict], lang: str = 'ko') -> str:
    """Display reported factors with source labels, without a pass/fail scale."""
    rows = []
    for record in records[:12]:
        value = record.get('value')
        if (record.get('record_kind') != 'reported_similarity_factor'
            or isinstance(value, bool) or not isinstance(value, (int,float))
            or not math.isfinite(value) or not 0 <= value <= 100):
            continue
        label = ' / '.join(record.get('pair_labels',[])) or ('문서 기재값' if lang=='ko' else 'Reported value')
        source = record.get('location','')
        rows.append(f'<div class="ctd-f2-row"><span>{escape(label[:100])}<small>{escape(source)}</small></span>'
                    f'<div class="ctd-f2-track"><i style="width:{value:.3f}%"></i></div><b>{value:g}</b></div>')
    if not rows:
        return ''
    title = '비교용출 · 문서 기재 f2' if lang=='ko' else 'Dissolution · reported f2'
    note = ('원문에 기재된 값입니다. 계산의 적용성이나 생물학적동등성을 판정한 그래프가 아닙니다.' if lang=='ko'
            else 'Values as reported. The chart does not assess calculation applicability or in-vivo bioequivalence.')
    return '''<style>
.ctd-f2{padding:18px 20px;margin:12px 0 20px;border:1px solid #d7e6e6;border-radius:13px;background:#fff;color:#245260}.ctd-f2 figcaption{font-size:.95rem;font-weight:650;margin-bottom:15px}.ctd-f2-row{display:grid;grid-template-columns:minmax(120px,1fr) 2fr 35px;gap:14px;align-items:center;margin:12px 0;font-size:.8rem}.ctd-f2-row small{display:block;color:#526d76;margin-top:4px}.ctd-f2-track{height:10px;background:#e9f0f2;border-radius:8px;overflow:hidden}.ctd-f2-track i{display:block;height:100%;background:#458b9c;border-radius:8px;transform-origin:left;animation:ctd-f2-reveal .7s ease-out}.ctd-f2 p{font-size:.76rem;line-height:1.6;color:#526d76;margin-bottom:0}@keyframes ctd-f2-reveal{from{transform:scaleX(0)}to{transform:scaleX(1)}}@media(prefers-reduced-motion:reduce){.ctd-f2-track i{animation:none}}
</style>'''+f'<figure class="ctd-f2" aria-label="{escape(title)}"><figcaption>{escape(title)}</figcaption>'+''.join(rows)+f'<p>{escape(note)}</p></figure>'
