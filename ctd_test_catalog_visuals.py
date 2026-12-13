"""Full-text visual navigation for source criteria; no comparison is inferred."""
from __future__ import annotations

from html import escape


STYLE = '''<style>
.ctdcatalog{color:#244c49}.ctdcatalog-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px;margin:9px 0 19px}.ctdcatalog-stat{padding:14px 16px;border:1px solid #dce7e2;border-radius:15px;background:linear-gradient(145deg,#fff,#f3f8f5);min-width:0}.ctdcatalog-stat b{font-size:1.7rem;line-height:1.2;letter-spacing:-.05em;color:#238a79;font-variant-numeric:tabular-nums;display:block}.ctdcatalog-stat span{display:block;margin-top:5px;font-size:.7rem;color:#6a8077}.ctdcatalog-stat.review b{color:#a37d43}.ctdcatalog-lane{--lane:#278b7d;display:flex;align-items:center;gap:11px;padding:15px 0 13px;border-bottom:2px solid color-mix(in srgb,var(--lane) 30%,white);margin:4px 0 13px}.ctdcatalog-lane[data-entity=product]{--lane:#8571ad}.ctdcatalog-lane[data-entity=unassigned]{--lane:#9b805b}.ctdcatalog-lane svg{width:32px;height:32px;flex:none;stroke:var(--lane);fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}.ctdcatalog-lane h4{margin:0!important;padding:0!important;color:var(--lane);font-size:1.02rem!important;font-weight:650!important}.ctdcatalog-lane p{margin:5px 0 0;color:#75877d;font-size:.67rem}.ctdcatalog-lane strong{margin-left:auto;font-size:1.8rem;line-height:1;color:var(--lane);font-variant-numeric:tabular-nums}.ctdcatalog-item{font-size:.78rem;color:#48675c;min-width:0;padding:1px 0 7px}.ctdcatalog-item[data-selected=true]{border-left:3px solid #49a28e;padding-left:12px}.ctdcatalog-criterion-label{font-size:.62rem;letter-spacing:.05em;color:#819086;margin:2px 0 5px}.ctdcatalog-criterion{white-space:pre-wrap;overflow-wrap:anywhere;word-break:normal;line-height:1.7;font-size:.86rem;font-weight:550;color:#2f574d;margin:0 0 10px;max-height:none;overflow:visible}.ctdcatalog-criterion.missing{font-weight:400;color:#997e55}.ctdcatalog-badges{display:flex;flex-wrap:wrap;gap:5px}.ctdcatalog-badge{border:1px solid #dfebe2;border-radius:18px;font-size:.62rem;padding:3px 7px;line-height:1.5;background:#f5f9f6;color:#6a8174}.ctdcatalog-badge.review{border-color:#e8ddc9;background:#fffbf2;color:#987844}.ctdcatalog-badge.plan{border-color:#d9e0ed;background:#f4f7fc;color:#73829b}.ctdcatalog-source{font-size:.63rem;color:#87938b;margin:8px 0 0;overflow-wrap:anywhere;line-height:1.5}.ctdcatalog-note{font-size:.67rem;color:#7c8c81;line-height:1.7;margin:8px 0 13px}
@keyframes ctdcatalog-arrive{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
@media(prefers-reduced-motion:no-preference){.ctdcatalog[data-animate=true] .ctdcatalog-stat,.ctdcatalog[data-animate=true].ctdcatalog-lane,.ctdcatalog[data-animate=true].ctdcatalog-item{animation:ctdcatalog-arrive .34s ease-out both;animation-delay:var(--catalog-delay,0ms)}}
.ctdcatalog[data-animate=false],.ctdcatalog[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){.ctdcatalog,.ctdcatalog *{animation:none!important;transition:none!important}}
@media(max-width:600px){.ctdcatalog-summary{grid-template-columns:repeat(2,minmax(0,1fr))}.ctdcatalog-stat{padding:12px}.ctdcatalog-stat b{font-size:1.4rem}.ctdcatalog-criterion{font-size:.79rem}}
</style>'''


def _t(lang, ko, en):
    return ko if lang == 'ko' else en


def _present(value):
    return value is not None and str(value).strip() != ''


def requires_verification(value):
    """OCR or a verification hold anywhere in the retained evidence stays held."""
    if isinstance(value, dict):
        if (value.get('verification_required') is True or value.get('ocr') is True
                or str(value.get('text_mode', '')).startswith('ocr')
                or any(value.get(key) in {'ocr_unverified', 'unverified', 'verification_required'}
                       for key in ('verification', 'source_verification', 'verification_status')
                       if isinstance(value.get(key), str))):
            return True
        return any(requires_verification(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(requires_verification(item) for item in value)
    return False


def planned_record(row):
    """Explicit source status only; the visual layer never promotes plans."""
    states = {'planned', 'pending', 'proposed', 'not_performed', 'not_conducted', '예정', '계획', '미실시'}
    return any(str(row.get(key, '')).strip().casefold() in states
               for key in ('status', 'study_status', 'evidence_status', 'record_kind'))


def entry_counts(entry):
    records = entry.get('records', [])
    return {'records': len(records), 'results': sum(_present(row.get('result')) and not planned_record(row) for row in records),
            'planned': sum(planned_record(row) for row in records),
            'unverified': sum(requires_verification(row) for row in records),
            'criterion': int(_present(entry.get('criterion')))}


def summary_html(entries, lang='ko', *, animate=True):
    stats = [entry_counts(entry) for entry in entries]
    values = [(len(entries), _t(lang, '전체 시험항목', 'All test items'), ''),
              (sum(row['criterion'] for row in stats), _t(lang, '기준 기재 항목', 'Items with stated criteria'), ''),
              (sum(row['results'] for row in stats), _t(lang, '결과 기재값', 'Stated result values'), ''),
              (sum(row['unverified'] for row in stats), _t(lang, '원문 대조 기재값', 'Values to verify'), 'review')]
    body = ''.join(f'<div class="ctdcatalog-stat {tone}"><b>{number}</b><span>{escape(label)}</span></div>' for number, label, tone in values)
    note = _t(lang, '원료와 완제의 모든 시험항목·기준을 원문 그대로 나란히 표시합니다. 항목명을 누르면 배치·시점별 상세 근거가 열립니다. 기재 건수는 적합 판정이나 검증 완료를 뜻하지 않습니다.',
              'All substance and product tests and literal criteria are shown side by side. Select a test name for batch/time-point evidence. Source counts do not establish compliance or completed verification.')
    return STYLE + f'<section class="ctdcatalog" data-animate="{str(bool(animate)).lower()}"><div class="ctdcatalog-summary">{body}</div><p class="ctdcatalog-note">{escape(note)}</p></section>'


def lane_header_html(entity, entries, lang='ko', *, animate=True):
    entity = entity if entity in {'substance', 'product'} else 'unassigned'
    label = {'substance': _t(lang, '원료 · API', 'Drug substance · API'),
             'product': _t(lang, '완제 · DP', 'Drug product · DP'),
             'unassigned': _t(lang, '대상 확인 필요', 'Scope unassigned')}[entity]
    paths = {'substance': '<path d="M10 3h8M12 3v9L5 23a3 3 0 0 0 2.5 4.5h13a3 3 0 0 0 2.5-4.5l-7-11V3M9 20h10"/>',
             'product': '<path d="M7 11a7 7 0 0 1 10-4l8 8a7 7 0 0 1-10 10l-8-8a7 7 0 0 1 0-6M10 10l12 12"/>',
             'unassigned': '<path d="M9 3h13v26H5V7h4M10 3v7H5M10 16h8M10 21h8"/>'}[entity]
    total = sum(entry_counts(entry)['criterion'] for entry in entries)
    subtitle = _t(lang, f'기준 기재 {total} · 전체 항목 {len(entries)}', f'{total} with criteria · {len(entries)} total items')
    return f'<header class="ctdcatalog ctdcatalog-lane" data-entity="{entity}" data-animate="{str(bool(animate)).lower()}"><svg viewBox="0 0 32 32" aria-hidden="true">{paths}</svg><div><h4>{escape(label)}</h4><p>{escape(subtitle)}</p></div><strong>{len(entries)}</strong></header>'


def criterion_html(entry, lang='ko', *, selected=False, animate=True, index=0):
    """No truncation or fixed-height window: every literal criterion stays visible."""
    criterion = entry.get('criterion')
    present = _present(criterion)
    text = str(criterion) if present else _t(lang, '기준 미식별 · 원문 확인 필요', 'Criterion not identified · check source')
    counts = entry_counts(entry)
    badges = []
    if entry.get('record_scope') == 'development_batch_comparison':
        badges.append((_t(lang, '개발 배치 비교', 'Development comparison'), ''))
    if entry.get('record_kind') == 'timepoint_observation':
        badges.append((_t(lang, '시점별 기재값', 'Time-point values'), ''))
    if counts['results']:
        badges.append((_t(lang, f"결과 {counts['results']}", f"{counts['results']} results"), ''))
    elif not counts['planned']:
        badges.append((_t(lang, '결과 미식별', 'Results not identified'), ''))
    if counts['planned']:
        badges.append((_t(lang, f"계획 {counts['planned']} · 결과와 구분", f"{counts['planned']} planned · separate from results"), 'plan'))
    if counts['unverified']:
        badges.append((_t(lang, f"원문 대조 {counts['unverified']}", f"Verify source: {counts['unverified']}"), 'review'))
    badges_html = ''.join(f'<span class="ctdcatalog-badge {tone}">{escape(label)}</span>' for label, tone in badges)
    source = ' · '.join(str(entry.get(key)) for key in ('document_name', 'location') if _present(entry.get(key)))
    return (f'<article class="ctdcatalog ctdcatalog-item" data-entry="{escape(str(entry.get("id", "")), quote=True)}" data-selected="{str(bool(selected)).lower()}" data-animate="{str(bool(animate)).lower()}" style="--catalog-delay:{min(max(int(index), 0), 8) * 25}ms">'
            f'<div class="ctdcatalog-criterion-label">{escape(_t(lang,"시험기준 · 원문 표기","Test criterion · as stated"))}</div>'
            f'<p class="ctdcatalog-criterion{" missing" if not present else ""}">{escape(text)}</p>'
            f'<div class="ctdcatalog-badges">{badges_html}</div><p class="ctdcatalog-source">{escape(source)}</p></article>')
