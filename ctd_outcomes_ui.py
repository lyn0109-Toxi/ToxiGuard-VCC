"""Visual CTD outcomes using source-linked records, without inventing conclusions.

The data model owns extraction and numeric comparisons. This module only presents
those records; a missing measurement is never converted to zero or interpolated.
"""
from __future__ import annotations

from base64 import b64encode
from hashlib import sha256
from html import escape
import math
import json

import pandas as pd
import streamlit as st


STYLE = """<style>
.ctdo{color:#214d48;margin:12px 0 20px}.ctdo-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin:8px 0 13px}.ctdo-head h3{font-size:1.05rem!important;color:#214d48;margin:0!important;padding:0!important;letter-spacing:-.025em}.ctdo-head span{font-size:.65rem;color:#71897e;letter-spacing:.06em}
.ctdo-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}.ctdo-card{--tone:#168a7b;min-width:0;padding:17px 17px 15px;border:1px solid #d9e7e0;border-radius:18px;background:linear-gradient(145deg,#fff,#f5faf7);overflow:hidden}.ctdo-card:nth-child(2){--tone:#8878b6;background:linear-gradient(145deg,#fff,#f8f6fc)}.ctdo-card:nth-child(3){--tone:#4a8da3;background:linear-gradient(145deg,#fff,#f2f8fa)}.ctdo-card:nth-child(4){--tone:#ad844f;background:linear-gradient(145deg,#fff,#fbf8f2)}.ctdo-card[data-empty=true]{background:#f8faf8;border-style:dashed}.ctdo-top{display:flex;align-items:center;gap:8px;font-size:.76rem;color:#55746a}.ctdo-icon{display:grid;place-items:center;width:28px;height:28px;flex:none;border-radius:9px;background:color-mix(in srgb,var(--tone) 9%,white)}.ctdo-icon img{width:19px;height:19px;display:block}.ctdo-card strong{display:block;line-height:1.3;font-size:clamp(1.08rem,1.8vw,1.6rem);font-variant-numeric:tabular-nums;letter-spacing:-.035em;color:var(--tone);margin:13px 0 7px;overflow-wrap:anywhere}.ctdo-card p{font-size:.68rem;line-height:1.65;color:#6a8077;margin:0;min-height:2.4em;overflow-wrap:anywhere}.ctdo-pips{display:flex;gap:4px;margin-top:12px;height:4px}.ctdo-pips i{display:block;background:var(--pip,#b6d8ca);border-radius:4px;width:var(--w,20%)}
.ctdo-note{font-size:.69rem;line-height:1.7;color:#6e8278;margin:10px 0 0}.ctdo-detail{padding:17px 20px;border:1px solid #dce8e2;border-radius:16px;background:#fff;margin:8px 0 12px}.ctdo-detail h4{font-size:.91rem!important;color:#315e55;margin:0 0 9px!important;padding:0!important}.ctdo-detail p{font-size:.76rem;line-height:1.7;color:#5f786e;margin:5px 0}.ctdo-badges{display:flex;flex-wrap:wrap;gap:6px;margin:9px 0}.ctdo-badge{display:inline-block;font-size:.65rem;line-height:1.6;padding:3px 8px;border:1px solid #dce6df;border-radius:20px;color:#58776a;background:#f6faf7}.ctdo-badge.review{color:#9a733c;border-color:#eadfc7;background:#fffbf3}.ctdo-badge.outside{color:#a8593d;border-color:#eccfc1;background:#fff6f1}.ctdo-kpi{display:flex;gap:22px;flex-wrap:wrap;margin:10px 0}.ctdo-kpi strong{display:block;color:#286f62;font-size:1.7rem;font-variant-numeric:tabular-nums}.ctdo-kpi small{display:block;font-size:.67rem;color:#6c8177}.ctdo-empty{padding:18px 20px;border:1px dashed #d5e1d8;border-radius:14px;background:#f8faf8;color:#647e70;font-size:.78rem;line-height:1.75;margin:9px 0 13px}
.ctdo-life{margin:8px 0 14px;padding:18px 20px;border:1px solid #e5e2d8;border-radius:16px;background:#fffdf9}.ctdo-life h4{font-size:.92rem!important;color:#6c5f43;margin:0 0 15px!important;padding:0!important}.ctdo-life-row{display:grid;grid-template-columns:minmax(100px,1fr) minmax(80px,2fr) auto;align-items:center;gap:12px;margin:12px 0}.ctdo-life-label{font-size:.7rem;color:#687e70;overflow-wrap:anywhere}.ctdo-life-label small{font-size:.63rem;color:#8b968b;display:block;margin-top:3px}.ctdo-life-track{height:10px;border-radius:6px;background:#f0f0e9;overflow:hidden}.ctdo-life-fill{height:100%;width:var(--extent);background:#b4d9ce;border-radius:6px;transform-origin:left}.ctdo-life-fill.claim{background:repeating-linear-gradient(115deg,#dfcda8,#dfcda8 5px,#f0e7d6 5px,#f0e7d6 9px)}.ctdo-life-value{font-size:.84rem;color:#365e51;white-space:nowrap;font-variant-numeric:tabular-nums}.ctdo-life-legend{display:flex;gap:16px;flex-wrap:wrap;font-size:.65rem;color:#7a8272;margin-bottom:12px}.ctdo-life-legend span:before{content:'';width:15px;height:5px;border-radius:4px;background:#b4d9ce;display:inline-block;vertical-align:middle;margin-right:5px}.ctdo-life-legend span:first-child:before{background:repeating-linear-gradient(115deg,#dfcda8,#dfcda8 3px,#f0e7d6 3px,#f0e7d6 5px)}
@keyframes ctdo-reveal{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}@keyframes ctdo-extend{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@media(prefers-reduced-motion:no-preference){.ctdo[data-animate=true] .ctdo-card{animation:ctdo-reveal .35s ease-out both}.ctdo[data-animate=true] .ctdo-card:nth-child(2){animation-delay:.04s}.ctdo[data-animate=true] .ctdo-card:nth-child(3){animation-delay:.08s}.ctdo[data-animate=true] .ctdo-card:nth-child(4){animation-delay:.12s}.ctdo[data-animate=true] .ctdo-life-fill{animation:ctdo-extend .45s ease-out both}}
.ctdo[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){.ctdo *{animation:none!important;transition:none!important}}
@media(max-width:850px){.ctdo-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.ctdo-head span{display:none}.ctdo-card strong{font-size:1.4rem}}@media(max-width:480px){.ctdo-card{padding:13px 12px;border-radius:14px}.ctdo-grid{gap:8px}.ctdo-top{font-size:.7rem;gap:6px}.ctdo-icon{width:25px;height:25px}.ctdo-card strong{font-size:1.15rem}.ctdo-card p{font-size:.63rem}.ctdo-detail,.ctdo-life{padding:15px}.ctdo-life-row{grid-template-columns:minmax(70px,1fr) minmax(50px,1.3fr) auto;gap:7px}.ctdo-life-value{font-size:.72rem}}
</style>"""

_ICONS = (
    '<path d="M8 3h8v4H8zM7 5H5v16h14V5h-3M8 12l2 2 5-5M8 18h8"/>',
    '<path d="M3 20h18M4 18V5M6 16l4-6 4 2 6-8M6 12l4 2 4-6 6-2"/>',
    '<path d="M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0M12 8v9M18 7h3M18 11h2"/>',
    '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2M7 2l-3 3M17 2l3 3"/>',
)
_TONES = ('#168a7b', '#8878b6', '#4a8da3', '#ad844f')


def _t(lang, ko, en):
    return ko if lang == 'ko' else en


def _text(value):
    return '' if value is None else str(value)


def _short(value, limit=100):
    text = ' '.join(_text(value).split())
    return text if len(text) <= limit else text[:limit - 1] + '…'


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _months(value, lang):
    return (f'{value:g} ' + _t(lang, '개월', 'months')) if _number(value) else _t(lang, '미식별', 'Not identified')


def _icon(index):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="'
           + _TONES[index] + '" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + _ICONS[index] + '</svg>')
    return '<img alt="" aria-hidden="true" src="data:image/svg+xml;base64,' + b64encode(svg.encode()).decode() + '"/>'


def _ocr(record):
    if isinstance(record, dict):
        if (record.get('ocr') is True
                or any(record.get(key) == 'ocr_unverified' for key in
                       ('verification', 'source_verification', 'verification_status'))
                or _text(record.get('text_mode')).startswith('ocr')):
            return True
        return any(_ocr(value) for value in record.values() if isinstance(value, (dict, list, tuple)))
    if isinstance(record, (list, tuple)):
        return any(_ocr(value) for value in record)
    return False


def _verify(record, lang):
    if _ocr(record):
        return _t(lang, '스캔 인식값 · 대조 필요', 'OCR · verify source')
    if record.get('verification_required'):
        return _t(lang, '근거 확인 필요', 'Evidence review required')
    return _t(lang, '문서 기재값', 'Source-reported')


def _source_label(record):
    return ' · '.join(_text(record.get(key)) for key in ('document_name', 'location') if record.get(key))


def _entity(record, lang):
    role = record.get('entity_role')
    if role in {'reference_standard', 'reagent', 'excipient', 'packaging'}:
        return {'reference_standard': ('표준품', 'Reference standard'), 'reagent': ('시약', 'Reagent'),
                'excipient': ('첨가제', 'Excipient'), 'packaging': ('포장', 'Packaging')}[role][lang != 'ko']
    entity = record.get('entity', '')
    return {'substance': _t(lang, '원료', 'Substance'), 'product': _t(lang, '완제', 'Product'),
            'drug_substance': _t(lang, '원료', 'Substance'), 'drug_product': _t(lang, '완제', 'Product'),
            'unassigned': _t(lang, '구분 미확인', 'Scope unassigned')}.get(entity, _text(entity) or _t(lang, '구분 미확인', 'Scope unassigned'))


def _test_label(record):
    """Hide only a repeated exact context prefix; keep the source field intact."""
    test = _text(record.get('test'))
    condition = _text(record.get('condition'))
    prefix = condition + ' · '
    return test[len(prefix):] if condition and test.startswith(prefix) else test


def _raw_factor(record):
    return _text(record.get('raw_value', record.get('raw', record.get('value_raw', record.get('value', record.get('numeric_value', ''))))))


_PERIOD_STATUSES = frozenset({'proposed', 'document_stated', 'approved_as_stated'})
_NON_DRUG_PERIOD_ROLES = frozenset({'reference_standard', 'reagent', 'excipient', 'packaging'})
_PERIOD_LABELS = {
    'proposed': ('제안', 'Proposed'),
    'document_stated': ('문서 기재', 'Source stated'),
    'approved_as_stated': ('승인으로 기재 · 확인 전', 'Stated as approved · unverified'),
    'not_established_as_stated': ('미확립·근거 부족으로 기재', 'Stated as unestablished or unsupported'),
}


def _period_claims(claims):
    """Only affirmative source periods belong on the duration lanes."""
    return [claim for claim in claims if claim.get('claim_status') in _PERIOD_STATUSES
            and claim.get('entity_role') not in _NON_DRUG_PERIOD_ROLES]


def outcomes_summary_html(outcomes, lang='ko', *, animate=True):
    """Four literal result summaries; no inferred completeness or approval score."""
    quality = outcomes.get('quality', {})
    summary = quality.get('summary', {})
    total = len(quality.get('records', []))
    within, outside = summary.get('within', 0), summary.get('outside', 0)
    held = summary.get('unassessed', max(0, total - within - outside))
    equivalence = outcomes.get('equivalence', {})
    factors, be = equivalence.get('similarity_factors', []), equivalence.get('bioequivalence', [])
    statements = equivalence.get('statements', [])
    unresolved = equivalence.get('unresolved', [])
    conclusions = {r.get('reported_conclusion') for r in statements}
    if len(conclusions & {'positive', 'negative', 'unclear'}) > 1:
        equivalence_value = _t(lang, '문서 결론 혼재', 'Mixed source conclusions')
    elif 'negative' in conclusions:
        equivalence_value = _t(lang, '문서상 비동등·비유사', 'Source states non-equivalence')
    elif 'positive' in conclusions:
        equivalence_value = _t(lang, '문서상 동등·유사', 'Source states equivalence/similarity')
    elif statements:
        equivalence_value = _t(lang, '문서 결론 보류', 'Source conclusion unresolved')
    elif len(factors) == 1 and not be:
        equivalence_value = 'f₂ ' + _short(_raw_factor(factors[0]), 24)
    elif be or factors:
        equivalence_value = str(len(be) + len(factors)) + _t(lang, '개 지표 · 검토', ' indicators · review')
    elif unresolved:
        equivalence_value = _t(lang, '수치 채택 보류', 'Numeric candidates held')
    else:
        equivalence_value = _t(lang, '판정 근거 미식별', 'Evidence not identified')
    stability = outcomes.get('stability', {})
    claims = outcomes.get('shelf_life', {}).get('claims', [])
    drug_claims = [claim for claim in claims if claim.get('entity_role') not in _NON_DRUG_PERIOD_ROLES]
    usable_claims = _period_claims(claims)
    held_claims = len(drug_claims) - len(usable_claims)
    other_periods = len(claims) - len(drug_claims)
    durations = list(dict.fromkeys(c.get('months') for c in usable_claims if _number(c.get('months'))))
    if len(usable_claims) == 1 and len(durations) == 1:
        claim = usable_claims[0]
        claim_prefix = {'proposed': _t(lang, '제안 ', 'Proposed '),
                        'approved_as_stated': _t(lang, '승인 표기 ', 'Stated approved ')}.get(claim.get('claim_status'), _t(lang, '문서 기재 ', 'Stated '))
        period_prefix = _t(lang, '재시험 ', 'Retest ') if claim.get('claim_kind') == 'retest_period' else ''
        shelf_value = claim_prefix + period_prefix + _months(durations[0], lang)
    elif usable_claims:
        shelf_value = str(len(usable_claims)) + _t(lang, '개 기간 표기', ' period claims')
    elif drug_claims:
        shelf_value = _t(lang, '기간 설정 보류', 'Period not established')
    else:
        shelf_value = _t(lang, '기간 미식별', 'Period not identified')
    cards = [
        (_t(lang, '품질 · 기준과 결과', 'Quality · criteria & results'),
         _t(lang, f'수치 범위 밖 {outside}', f'Numeric outside {outside}') if outside else
         _t(lang, f'수치 기준 내 {within}', f'Numeric within {within}') if within else
         str(total) + _t(lang, '개 기록 · 검토', ' records · review') if total else _t(lang, '결과 미식별', 'No result identified'),
         _t(lang, f'전체 {total} · 기준 내 {within} · 검토 {held}', f'Total {total} · within {within} · review {held}'),
         bool(total)),
        (_t(lang, '의약품동등성', 'Equivalence'),
         equivalence_value,
         (_t(lang, f'생동 CI {len(be)} · 비교용출 f₂ {len(factors)}', f'BE intervals {len(be)} · dissolution f₂ {len(factors)}')
          + (_t(lang, f' · 채택 보류 {len(unresolved)}', f' · held {len(unresolved)}') if unresolved else '')),
         bool(be or factors or statements or unresolved or equivalence.get('dissolution_points'))),
        (_t(lang, '안정성 결과', 'Stability observations'),
         _months(stability.get('observed_months'), lang) if _number(stability.get('observed_months')) else
         str(len(stability.get('observations', []))) + _t(lang, '개 기재값', ' observations') if stability.get('observations') else _t(lang, '결과 미식별', 'No result identified'),
         _t(lang, '기재 관찰시점 최대 · 조건별 상세 확인', 'Longest reported observation · inspect conditions'),
         bool(stability.get('observations'))),
        (_t(lang, '사용기간 · 재시험기간', 'Shelf life · retest period'),
         shelf_value,
         (_t(lang, f'미확립·확인 보류 {held_claims}건', f'{held_claims} unestablished / held claims') if held_claims else
          _t(lang, f'표준품 등 별도 대상 기간 {other_periods}건', f'{other_periods} periods concern other materials') if other_periods else
          _t(lang, '문서 명시값 · 제안/승인 표기 구분', 'Explicit source period · proposal/status retained')),
         bool(drug_claims)),
    ]
    elements = []
    source_groups = (
        quality.get('records', []),
        be + factors + statements,
        stability.get('observations', []),
        claims,
    )
    for index, (title, value, note, found) in enumerate(cards):
        if any(_ocr(record) for record in source_groups[index]):
            note += _t(lang, ' · OCR 원문 대조 필요', ' · OCR source verification required')
        pips = ''
        if index == 0 and total:
            pips = '<div class="ctdo-pips" aria-hidden="true">' + ''.join(
                '<i style="--w:' + f'{100 * count / total:.4f}' + '%;--pip:' + tone + '"></i>'
                for count, tone in ((within, '#72b6a2'), (outside, '#ce8c6d'), (max(0, total - within - outside), '#d7c9a6')) if count) + '</div>'
        elements.append('<article class="ctdo-card" data-empty="' + str(not found).lower() + '"><div class="ctdo-top"><span class="ctdo-icon">'
                        + _icon(index) + '</span>' + escape(title) + '</div><strong>' + escape(value) + '</strong><p>' + escape(note) + '</p>' + pips + '</article>')
    return STYLE + '<section class="ctdo" data-animate="' + str(bool(animate)).lower() + '" aria-label="' + _t(lang, 'CTD 핵심 결과', 'CTD key outcomes') + '"><div class="ctdo-head"><h3>' + _t(lang, '이 문서에서 확인한 결과', 'What the document reports') + '</h3><span>QUALITY / EQUIVALENCE / STABILITY</span></div><div class="ctdo-grid">' + ''.join(elements) + '</div><p class="ctdo-note">' + _t(lang, '수치는 가져온 문서의 기재값입니다. 비교용출과 생동은 구분하며, 관찰기간을 승인 유효기간으로 확정하지 않습니다.', 'Values come from the imported documents. Dissolution and in-vivo bioequivalence remain distinct; observation duration does not establish an approved shelf life.') + '</p></section>'


def outcomes_timeline_html(shelf_life, series, lang='ko', *, animate=True):
    """Separate claim and observation lanes. Their juxtaposition is not linkage."""
    claims = _period_claims(shelf_life.get('claims', []))
    observed = [row for row in series if _number(row.get('observed_months'))]
    values = [c['months'] for c in claims if _number(c.get('months'))] + [s['observed_months'] for s in observed]
    if not values:
        return ''
    scale = max(values) or 1
    lanes = []
    kind_labels = {'shelf_life': ('사용기간', 'Shelf life'), 'retest_period': ('재시험기간', 'Retest period'), 'expiry_date': ('유효기한 날짜', 'Expiry date')}
    statuses = _PERIOD_LABELS
    for record in claims[:10]:
        months = record.get('months')
        if not _number(months):
            continue
        kind = kind_labels.get(record.get('claim_kind'), ('기간', 'Period'))[lang != 'ko']
        status = statuses.get(record.get('claim_status'), ('상태 미확인', 'Status unverified'))[lang != 'ko']
        label = _entity(record, lang) + ' · ' + kind
        note = status + (' · ' + _short(record.get('conditions'), 70) if record.get('conditions') else '')
        lanes.append((label, note, months, 'claim'))
    for record in observed[:10]:
        label = _entity(record, lang) + ' · ' + _t(lang, '관찰시점', 'Observation')
        note = ' · '.join(value for value in (_text(record.get('batch')), _test_label(record), _text(record.get('condition'))) if value)
        lanes.append((label, note, record['observed_months'], 'observed'))
    html = ''.join('<div class="ctdo-life-row"><div class="ctdo-life-label">' + escape(label) + '<small>' + escape(_short(note, 110)) + '</small></div><div class="ctdo-life-track" aria-hidden="true"><div class="ctdo-life-fill ' + mode + '" style="--extent:' + f'{100 * max(0, months) / scale:.4f}' + '%"></div></div><div class="ctdo-life-value">' + escape(_months(months, lang)) + '</div></div>' for label, note, months, mode in lanes)
    return STYLE + '<section class="ctdo" data-animate="' + str(bool(animate)).lower() + '"><div class="ctdo-life"><h4>' + _t(lang, '명시된 기간과 실제 관찰시점', 'Stated periods and observed time points') + '</h4><div class="ctdo-life-legend"><span>' + _t(lang, '문서 명시기간', 'Stated period') + '</span><span>' + _t(lang, '결과가 기재된 관찰시점', 'Time point with a reported result') + '</span></div>' + html + '<p class="ctdo-note">' + _t(lang, '각 줄은 별도의 근거입니다. 배치·포장·보관조건 및 기간 설정 근거의 적용 관계를 확인하세요. 관찰시점에서 유효기간을 외삽하지 않았습니다.', 'Each lane has its own evidence. Verify batch, packaging, storage conditions and applicability of the period rationale. No shelf life was extrapolated from observation time.') + '</p></div></section>'


def stability_chart_rows(series):
    """Use model-supplied months and numeric values; break at every missing point."""
    points = sorted((p for p in series.get('points', []) if _number(p.get('time_months'))), key=lambda p: p['time_months'])
    rows, segment = [], 0
    for point in points:
        value = point.get('value')
        # Even a numeric value cannot be plotted in an undeclared unit.
        if (not _number(value) or not (point.get('unit') or series.get('unit'))
                or (point.get('unit') and series.get('unit') and point['unit'] != series['unit'])):
            segment += 1
            continue
        rows.append({'months': point['time_months'], 'value': value, 'segment': str(segment),
                     'raw': _text(point.get('result')), 'timepoint': _text(point.get('timepoint')),
                     'source': _source_label(point)})
    return rows


def _empty(message):
    st.html('<div class="ctdo-empty">' + escape(message) + '</div>')


def _evidence(records, lang, title=None):
    if not records:
        return
    with st.expander(title or _t(lang, '근거 위치 · 확인 상태', 'Source locations · verification'), expanded=False):
        rows = [{_t(lang, '항목', 'Item'): _text(r.get('test', r.get('endpoint', r.get('claim_kind', '')))),
                 _t(lang, '대상', 'Scope'): _entity(r, lang),
                 _t(lang, '배치', 'Batch'): _text(r.get('batch')),
                 _t(lang, '문서', 'Document'): _text(r.get('document_name')),
                 _t(lang, '원문 위치', 'Source location'): _text(r.get('location')),
                 _t(lang, '확인 상태', 'Verification'): _verify(r, lang)} for r in records]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')


def _quality(data, lang, prefix, animate=True):
    records = data.get('records', [])
    if not records:
        _empty(_t(lang, '품질 기준과 결과를 연결할 기록이 아직 없습니다. 원료 3.2.S.4, 완제 3.2.P.5의 규격·배치분석 표를 함께 가져오세요.', 'No linked quality criteria/results are identified. Import substance 3.2.S.4 and product 3.2.P.5 specification and batch-analysis tables.'))
        return
    entities = list(dict.fromkeys(r.get('entity') or 'unassigned' for r in records))
    if len(entities) > 1:
        entity = st.radio(_t(lang, '품질 대상', 'Quality scope'), entities,
                          format_func=lambda v: _entity({'entity': v}, lang), horizontal=True, key=prefix + '_entity')
        records = [r for r in records if (r.get('entity') or 'unassigned') == entity]
    rows = []
    comparison_labels = {'within': ('수치 기준 내', 'Numeric within'), 'outside': ('수치 기준 밖', 'Numeric outside'), 'unassessed': ('검토 필요', 'Review required')}
    for record in records:
        comparison = record.get('comparison') if not _ocr(record) else 'unassessed'
        rows.append({_t(lang, '시험항목', 'Test'): record.get('test', ''),
                     _t(lang, '기준', 'Criterion'): record.get('criterion') or '—',
                     _t(lang, '결과', 'Result'): record.get('result') if record.get('result') not in (None, '') else _t(lang, '미기재', 'Not reported'),
                     _t(lang, '배치', 'Batch'): record.get('batch', ''),
                     _t(lang, '수치 대조', 'Numeric comparison'): comparison_labels.get(comparison, ('검토 필요', 'Review required'))[lang != 'ko']})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch', height=min(310, 42 + 35 * len(rows)))
    choice = st.selectbox(_t(lang, '기준 대비 결과 보기', 'Inspect result against criterion'), range(len(records)),
                          format_func=lambda n: ' · '.join(_text(records[n].get(k)) for k in ('test', 'batch', 'timepoint') if records[n].get(k)) or _t(lang, f'기록 {n + 1}', f'Record {n + 1}'), key=prefix + '_metric')
    selected = records[choice]
    from ctd_visuals import STYLE as RANGE_STYLE, metric_range
    chart = metric_range(selected, lang) if not _ocr(selected) else ''
    if chart:
        st.html(RANGE_STYLE + '<div class="ctdo" data-animate="' + str(bool(animate)).lower() + '">' + chart + '</div>')
    else:
        st.caption(_t(lang, '단위·환산 기준·기준 적용 관계가 확인된 수치만 범위 그래프로 표시합니다.', 'Range graphics require established units, reporting basis and criterion applicability.'))
    st.caption(_t(lang, '수치 대조는 배치 출하·제품 품질의 최종 판정과 구분합니다.', 'Numeric comparison is distinct from final batch release or product quality disposition.'))
    _evidence(records, lang)


def _statements(records, lang):
    if not records:
        return
    with st.expander(_t(lang, '문서에 기재된 결론', 'Conclusions stated by the document'), expanded=False):
        for record in records:
            st.text(_text(record.get('statement')))
            st.caption(_source_label(record) + ' · ' + _verify(record, lang))
        st.caption(_t(lang, '문서 작성자의 결론이며, 앱이 규제 승인이나 최종 적합을 판정한 결과는 아닙니다.', 'These are source-author conclusions; they are not app-issued regulatory approval or final conformity decisions.'))


def _equivalence(data, lang, prefix):
    be = data.get('bioequivalence', [])
    factors = data.get('similarity_factors', [])
    points = data.get('dissolution_points', [])
    unresolved = data.get('unresolved', [])
    if not (be or factors or points or data.get('statements') or unresolved):
        _empty(_t(lang, '생동 신뢰구간·비교용출 결과가 미식별입니다. 생동 보고서의 AUC/Cmax 결과 또는 비교용출 표와 판정 근거를 가져오세요.', 'No BE confidence intervals or comparative dissolution results are identified. Import AUC/Cmax results or comparative dissolution tables and rationale.'))
        return
    if be:
        st.markdown('##### ' + _t(lang, '생물학적동등성 · 문서 기재 신뢰구간', 'Bioequivalence · source confidence intervals'))
        rows = [{_t(lang, '평가변수', 'Endpoint'): r.get('endpoint', ''),
                 _t(lang, '신뢰구간', 'Confidence interval'): f"{_text(r.get('ci_lower'))}–{_text(r.get('ci_upper'))} {_text(r.get('unit'))}",
                 _t(lang, '점추정', 'Point estimate'): r.get('ratio') if r.get('ratio') is not None else '—',
                 _t(lang, '확인 상태', 'Verification'): _verify(r, lang)} for r in be]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')
        ci_index = st.selectbox(_t(lang, '생동 신뢰구간 보기', 'Inspect BE confidence interval'), range(len(be)),
                                format_func=lambda n: ' · '.join(_text(be[n].get(k)) for k in ('endpoint', 'study_id', 'location') if be[n].get(k)), key=prefix + '_ci')
        ci = be[ci_index]
        if ci.get('unit') and _number(ci.get('ci_lower')) and _number(ci.get('ci_upper')) and ci['ci_lower'] <= ci['ci_upper']:
            ci_row = {'endpoint': _text(ci.get('endpoint')), 'lower': ci['ci_lower'], 'upper': ci['ci_upper']}
            layers = [{'mark': {'type': 'rule', 'strokeWidth': 5, 'color': '#8878b6'},
                       'encoding': {'x': {'field': 'lower', 'type': 'quantitative', 'title': _text(ci.get('confidence_level', '')) + _t(lang, '% 문서 기재 신뢰구간', '% source confidence interval') + ' (' + _text(ci.get('unit')) + ')', 'scale': {'zero': False}},
                                    'x2': {'field': 'upper'}, 'y': {'field': 'endpoint', 'type': 'nominal', 'title': None},
                                    'tooltip': [{'field': k} for k in ('endpoint', 'lower', 'upper')]}}]
            if _number(ci.get('ratio')):
                ci_row['ratio'] = ci['ratio']
                layers.append({'mark': {'type': 'point', 'filled': True, 'size': 100, 'color': '#5f508f'},
                               'encoding': {'x': {'field': 'ratio', 'type': 'quantitative'}, 'y': {'field': 'endpoint', 'type': 'nominal', 'title': None}, 'tooltip': [{'field': 'ratio'}]}})
            st.vega_lite_chart(pd.DataFrame([ci_row]), {'height': 90, 'layer': layers,
                'config': {'view': {'stroke': None}, 'axis': {'gridColor': '#eeeaf4', 'domain': False}}}, width='stretch')
        elif not ci.get('unit'):
            st.caption(_t(lang, '신뢰구간 단위가 미명시되어 그래프는 보류하고 기재값을 표시합니다.', 'The interval unit is unstated; source values are retained without plotting.'))
        st.caption(_t(lang, '투여조건·시험설계·평가변수·적용 허용범위와 함께 해석하세요.', 'Interpret alongside dosing conditions, study design, endpoints and applicable limits.'))
    if factors:
        st.markdown('##### ' + _t(lang, '비교용출 · 문서 기재 f₂', 'Comparative dissolution · reported f₂'))
        st.html('<div class="ctdo-detail"><div class="ctdo-kpi">' + ''.join('<div><strong>' + escape(_raw_factor(r)) + '</strong><small>' + escape(_short(' · '.join(_text(r.get(k)) for k in ('medium', 'series', 'location') if r.get(k)), 90)) + '</small></div>' for r in factors[:8]) + '</div><p>' + _t(lang, '문서 기재값 · 생동 결과와 구분', 'Source-reported · distinct from in-vivo BE') + '</p></div>')
    if points:
        from pdf_semantic_data import dissolution_datasets, dissolution_plot_rows, dissolution_axis_domains
        datasets = dissolution_datasets(points, {p.get('id') for p in points})
        if datasets:
            choices = list(datasets)
            index = st.selectbox(_t(lang, '비교용출 그래프', 'Comparative dissolution profile'), range(len(choices)),
                                 format_func=lambda n: ' · '.join(_text(datasets[choices[n]][0].get(k)) for k in ('document_name', 'location') if datasets[choices[n]][0].get(k)), key=prefix + '_dissolution')
            selected = datasets[choices[index]]
            media = list(dict.fromkeys(p.get('medium', '') for p in selected))
            if len(media) > 1:
                medium = st.radio(_t(lang, '용출액', 'Medium'), media, horizontal=True, key=prefix + '_medium')
                selected = [p for p in selected if p.get('medium', '') == medium]
            rows = dissolution_plot_rows(selected)
            if rows:
                axes = dissolution_axis_domains(datasets[choices[index]])
                st.vega_lite_chart(pd.DataFrame(rows), {'height': 235, 'mark': {'type': 'line', 'point': True, 'strokeWidth': 2.5},
                    'encoding': {'x': {'field': 'time', 'type': 'quantitative', 'title': _t(lang, '시간 (분)', 'Time (minutes)'), 'scale': {'domain': axes['time'], 'nice': False}},
                                 'y': {'field': 'value', 'type': 'quantitative', 'title': _t(lang, '용출 기재값', 'Reported dissolution') + ' (' + _text(choices[index][3]) + ')', 'scale': {'domain': axes['value']}},
                                 'color': {'field': 'series', 'type': 'nominal', 'title': None, 'scale': {'range': list(_TONES)}},
                                 'detail': {'field': 'segment', 'type': 'nominal'},
                                 'tooltip': [{'field': k} for k in ('series', 'medium', 'time', 'raw')]},
                    'config': {'view': {'stroke': None}, 'legend': {'orient': 'bottom'}, 'axis': {'gridColor': '#e8eee8'}}}, width='stretch')
                blanks = sum(p.get('raw') == '' for p in selected)
                st.caption(_t(lang, f'원문 빈칸 {blanks}개 유지 · 빈칸에서 선을 끊고 값을 보간하지 않습니다.', f'{blanks} source blanks retained · lines break at missing values; no interpolation.'))
    _statements(data.get('statements', []), lang)
    _evidence(be + factors, lang)
    if unresolved:
        st.caption(_t(lang, f'부정·정정·기준·계획 문구 등 {len(unresolved)}건은 실측 신뢰구간으로 채택하지 않았습니다.',
                      f'{len(unresolved)} statements were held from measured intervals because of negation, correction, criterion or planned wording.'))
        _evidence(unresolved, lang, _t(lang, '수치 채택 보류 · 근거 위치', 'Held numeric candidates · sources'))


def _stability(data, lang, prefix):
    series = data.get('series', [])
    if not series:
        _empty(_t(lang, '배치·시험항목·시점이 연결된 안정성 결과가 미식별입니다. 3.2.P.8 또는 3.2.S.7의 장기·가속·가혹 시험 결과 표를 가져오세요.', 'No batch/test/time-point stability series is identified. Import long-term, accelerated or stress result tables in 3.2.P.8 or 3.2.S.7.'))
        _statements(data.get('statements', []), lang)
        return
    index = st.selectbox(_t(lang, '안정성 결과 보기', 'Stability result series'), range(len(series)),
                         format_func=lambda n: ' · '.join(value for value in (_entity(series[n], lang), _text(series[n].get('batch')), _short(_test_label(series[n]), 55), _short(series[n].get('condition'), 75)) if value), key=prefix + '_series')
    selected = series[index]
    rows = stability_chart_rows(selected)
    numeric_points = [p for p in selected.get('points', [])
                      if _number(p.get('time_months')) and _number(p.get('value'))]
    point_units = {_text(p.get('unit')) for p in numeric_points if p.get('unit')}
    missing_point_unit = any(not p.get('unit') for p in numeric_points)
    unclear_units = not selected.get('unit') and bool(numeric_points) and (missing_point_unit or len(point_units) > 1)
    badges = [_entity(selected, lang), selected.get('batch'), selected.get('condition') or _t(lang, '조건 연결 미확인', 'Condition not linked'), selected.get('unit')]
    st.html('<div class="ctdo-badges">' + ''.join('<span class="ctdo-badge">' + escape(_text(value)) + '</span>' for value in badges if value) + '</div>')
    if unclear_units:
        st.warning(_t(lang, '시리즈 공통 단위가 없고 그래프 후보의 단위가 미기재이거나 서로 달라 그래프를 보류합니다. 아래의 원문 값·단위·출처를 확인하세요.',
                      'The chart is withheld because the series unit is missing and candidate point units are missing or differ. Review the original values, units and sources below.'))
    elif rows:
        time_values = [p['time_months'] for p in selected.get('points', []) if _number(p.get('time_months'))]
        st.vega_lite_chart(pd.DataFrame(rows), {'height': 245, 'mark': {'type': 'line', 'point': {'filled': True, 'size': 60}, 'strokeWidth': 2.5, 'color': '#4a8da3'},
            'encoding': {'x': {'field': 'months', 'type': 'quantitative', 'title': _t(lang, '관찰시점 (개월)', 'Observation time (months)'), 'scale': {'domain': [min(time_values), max(time_values)], 'nice': False}, 'axis': {'tickCount': 6, 'format': '~g'}},
                         'y': {'field': 'value', 'type': 'quantitative', 'title': _short(_test_label(selected), 48) + ' (' + _text(selected.get('unit')) + ')', 'scale': {'zero': False}},
                         'detail': {'field': 'segment', 'type': 'nominal'},
                         'tooltip': [{'field': key} for key in ('timepoint', 'raw', 'source')]},
            'config': {'view': {'stroke': None}, 'axis': {'gridColor': '#e8eee8', 'domain': False}}}, width='stretch')
    else:
        st.caption(_t(lang, '시간·단위가 명시된 수치가 없어 시점별 기재값으로 표시합니다.', 'No numeric values with explicit time and units are available; source values are shown below.'))
    points = selected.get('points', [])
    st.dataframe(pd.DataFrame([{_t(lang, '시점', 'Time point'): p.get('timepoint') or _months(p.get('time_months'), lang),
                               _t(lang, '결과', 'Result'): p.get('result') if p.get('result') not in (None, '') else _t(lang, '미기재', 'Not reported'),
                               _t(lang, '점별 기록 단위', 'Point-level recorded unit'): p.get('unit') or _t(lang, '별도 미기재', 'Not separately recorded'),
                               _t(lang, '확인 상태', 'Verification'): _verify(p, lang)} for p in points]), hide_index=True, width='stretch', height=min(230, 42 + 35 * len(points)))
    st.caption(_t(lang, '점별 단위가 별도 미기재이면 그래프는 가능한 경우 시리즈 단위를 대체 사용합니다. 점별 단위가 시리즈 단위와 다르면 해당 점은 그래프에서 제외하지만 표에는 보존합니다.',
                  'When a point has no separately recorded unit, the chart uses the series unit as a fallback where available. A point with a different unit from the series is excluded from the chart but retained in the table.'))
    st.caption(_t(lang, '동일 표·배치·시험항목의 기재값을 표시합니다. 미기재는 그대로 남기며, 추세만으로 안정성 적합·유효기간을 확정하지 않습니다.', 'Values retain the same source table, batch and test. Missing results remain missing; trends alone do not establish stability conformity or shelf life.'))
    _statements(data.get('statements', []), lang)
    _evidence(points, lang)


def _shelf_life(data, stability, lang, animate):
    claims = data.get('claims', [])
    timeline = outcomes_timeline_html(data, stability.get('series', []), lang, animate=animate)
    if timeline:
        st.html(timeline)
    if claims:
        kinds = {'shelf_life': ('사용기간', 'Shelf life'), 'retest_period': ('재시험기간', 'Retest period'), 'expiry_date': ('유효기한 날짜', 'Expiry date')}
        statuses = _PERIOD_LABELS
        st.dataframe(pd.DataFrame([{_t(lang, '대상', 'Scope'): _entity(c, lang),
                                   _t(lang, '기간 구분', 'Period type'): kinds.get(c.get('claim_kind'), ('기간', 'Period'))[lang != 'ko'],
                                   _t(lang, '문서 명시값', 'Stated value'): c.get('value_raw', ''),
                                   _t(lang, '표기 상태', 'Source status'): statuses.get(c.get('claim_status'), ('상태 미확인', 'Status unverified'))[lang != 'ko'],
                                   _t(lang, '보관조건', 'Storage conditions'): _text(c.get('conditions'))} for c in claims]), hide_index=True, width='stretch')
        _evidence(claims, lang)
        held = sum(c.get('entity_role') not in _NON_DRUG_PERIOD_ROLES and c.get('claim_status') not in _PERIOD_STATUSES for c in claims)
        if held:
            st.info(_t(lang, f'미확립·근거 부족 또는 확인 보류로 기재된 기간 {held}건은 사용기간 타임라인에 채택하지 않았습니다.',
                       f'{held} unestablished, unsupported or held source periods are excluded from the shelf-life timeline.'))
        other_periods = sum(c.get('entity_role') in _NON_DRUG_PERIOD_ROLES for c in claims)
        if other_periods:
            st.caption(_t(lang, f'표준품·시약·첨가제·포장 등 {other_periods}건의 기간은 의약품 사용기간과 구분합니다.',
                          f'{other_periods} material periods are kept separate from medicinal-product shelf life.'))
    else:
        _empty(_t(lang, '사용기간·재시험기간의 명시값이 미식별입니다. 안정성 관찰시점을 사용기간으로 대신 채우지 않았습니다. 기간 설정 근거와 보관조건을 확인하세요.', 'No explicit shelf-life or retest-period claim is identified. Observation duration was not substituted for shelf life. Check period rationale and storage conditions.'))
    storage = data.get('storage_conditions', [])
    if storage:
        st.markdown('##### ' + _t(lang, '문서 보관조건', 'Storage wording in the document'))
        st.dataframe(pd.DataFrame([{_t(lang, '대상', 'Scope'): _entity(row, lang),
                                   _t(lang, '온도', 'Temperature'): ' · '.join(row.get('temperatures', [])) or '—',
                                   _t(lang, '습도', 'Humidity'): ' · '.join(row.get('humidities', [])) or '—',
                                   _t(lang, '보관 표기', 'Storage wording'): row.get('statement', row.get('raw', '')),
                                   _t(lang, '원문 위치', 'Source location'): _source_label(row)} for row in storage]), hide_index=True, width='stretch')
        st.caption(_t(lang, '별도로 추출한 보관조건입니다. 사용기간·재시험기간에 자동 연결하지 않았습니다.', 'These storage statements were extracted separately and were not automatically assigned to a shelf-life or retest claim.'))
    if data.get('conflicts'):
        st.warning(_t(lang, '기간 표기가 여러 근거에서 다르게 나타납니다. 대상·판본·제안/승인 상태를 대조하세요.', 'Period wording differs across evidence. Compare scope, version and proposed/approved source status.'))


def render(outcomes, lang='ko', prefix='ctd_outcomes', *, animate=True):
    """Compact overview followed by one selected domain; source excerpts stay hidden."""
    from stability_shelf_life_ui import render as render_projection, get_reviewed_assessment
    st.html(outcomes_summary_html(outcomes, lang, animate=animate))
    options = ['quality', 'equivalence', 'stability', 'shelf_life']
    labels = {'quality': ('품질', 'Quality'), 'equivalence': ('의약품동등성', 'Equivalence'),
              'stability': ('안정성 결과', 'Stability results'), 'shelf_life': ('사용기간', 'Shelf life')}
    signature_data = {section: {key: [record.get('id', record.get('document_id', '')) for record in records]
                                for key, records in outcomes.get(section, {}).items()
                                if isinstance(records, list) and records and isinstance(records[0], dict)}
                      for section in ('quality', 'equivalence', 'stability', 'shelf_life')}
    signature = sha256(json.dumps(signature_data, sort_keys=True, default=str).encode()).hexdigest()[:12]
    selected = st.radio(_t(lang, '결과 상세', 'Outcome details'), options,
                        format_func=lambda key: labels[key][lang != 'ko'], horizontal=True, key=prefix + '_domain')
    detail_prefix = prefix + '_' + signature
    projection = get_reviewed_assessment(outcomes, prefix=prefix + '_projection')
    if selected == 'quality':
        _quality(outcomes.get('quality', {}), lang, detail_prefix, animate)
    elif selected == 'equivalence':
        _equivalence(outcomes.get('equivalence', {}), lang, detail_prefix)
    elif selected == 'stability':
        projection = render_projection(outcomes, lang, prefix=prefix + '_projection', animate=animate)
        with st.expander(_t(lang, '시점별 결과·문서 결론', 'Time-point results and document conclusions'), expanded=False):
            _stability(outcomes.get('stability', {}), lang, detail_prefix)
    else:
        projection = render_projection(outcomes, lang, prefix=prefix + '_projection', animate=animate)
        with st.expander(_t(lang, '문서에 명시된 기간·보관조건', 'Source-stated periods and storage wording'), expanded=False):
            _shelf_life(outcomes.get('shelf_life', {}), outcomes.get('stability', {}), lang, animate)
    if outcomes.get('limited'):
        st.caption(_t(lang, '일부 자료를 읽지 못해 요약 범위가 제한됩니다. 미식별은 자료가 존재하지 않는다는 뜻이 아닙니다.', 'Some input could not be read. Unidentified data may exist outside the analysed content.'))
    with st.expander(_t(lang, '결과를 읽는 기준', 'How to read these outcomes'), expanded=False):
        st.markdown(_t(lang,
            '관찰기간과 문서에 제안된 유효기간을 구분합니다. [ICH Q1E · 안정성 데이터 평가](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q1e-evaluation-stability-data)\n\n'
            '생동 신뢰구간과 비교용출은 각각의 근거로 검토합니다. [ICH M13A · 생물학적동등성](https://www.fda.gov/media/165049/download) · '
            '[FDA · 용출시험 가이던스](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/dissolution-testing-immediate-release-solid-oral-dosage-forms)',
            'Observation duration and source-proposed shelf life are distinct. [ICH Q1E · stability data evaluation](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q1e-evaluation-stability-data)\n\n'
            'BE confidence intervals and comparative dissolution require their own evidence. [ICH M13A · bioequivalence](https://www.fda.gov/media/165049/download) · '
            '[FDA · dissolution guidance](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/dissolution-testing-immediate-release-solid-oral-dosage-forms)'))
    return projection

