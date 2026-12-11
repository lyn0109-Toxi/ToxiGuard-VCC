"""Session-only visual summaries: no illustrative values become project data."""
from html import escape
from vcc_design import line_icon


def session_snapshot(records, analysis=None):
    records = records if isinstance(records, list) else []
    analysis = analysis if isinstance(analysis, dict) else {}
    identities = [r.get('file_id') for r in records]
    reported = [r.get('id') for r in analysis.get('report', {}).get('documents', [])]
    matched = bool(records) and all(identities) and sorted(identities) == sorted(reported)
    pages = [r.get('result', {}).get('pdf_pages') for r in records]
    known_pages = [p for p in pages if type(p) is int and p >= 0]
    snapshot = {'documents': len(records), 'pages': sum(known_pages) if known_pages else None,
                'fields': None, 'tests': None, 'product': '', 'analysis_linked': matched}
    if matched:
        from ctd_test_catalog import build_test_catalog
        quality = analysis.get('intelligence', {}).get('quality', {})
        snapshot['tests'] = len(build_test_catalog(quality.get('controls', [])))
        snapshot['fields'] = len(analysis.get('document_data', {}).get('structured_data', {}).get('facts', []))
        names = list(dict.fromkeys(str(row.get('value')) for row in quality.get('identity', {}).get('product', []) if row.get('value')))
        snapshot['product'] = ' · '.join(names[:2])
    return snapshot


def session_board_html(snapshot, lang='ko'):
    ko = lang == 'ko'
    loaded = snapshot.get('documents', 0) > 0
    title = ('이번 세션의 문서' if ko else 'Documents in this session') if loaded else ('문서를 넣으면, 데이터가 보입니다' if ko else 'Add a document. Reveal its data.')
    labels = [('documents', '문서', 'Documents'), ('pages', 'PDF 페이지', 'PDF pages'),
              ('tests', '시험항목', 'Test items'), ('fields', '구조화 필드', 'Structured fields')]
    icons = ('document', 'pages', 'tests', 'fields')
    shapes = ('M9 3h10l5 5v20H9z M19 3v7h5 M13 15h7 M13 20h7',
              'M11 7h13v21H11z M7 23H5V3h15',
              'M10 4v8L5 25q-1 3 3 3h15q4 0 2-4l-6-12V4 M8 4h13 M8 20h14',
              'M5 23h4v5H5z M13 16h4v12h-4z M21 7h4v21h-4z')
    tiles = []
    colors=('#418b76','#6d9dbb','#9281b2','#ba965e')
    for index, ((key, kr, en), icon, path) in enumerate(zip(labels, icons, shapes)):
        value = snapshot.get(key) if loaded else None
        shown = '—' if value is None else f'{value:,}'
        tiles.append(f'<div class="vcc-session-tile" style="--tile-delay:{index*65}ms"><span class="vcc-session-icon" aria-hidden="true">'+line_icon(path,color=colors[index],viewbox='0 0 32 32')+'</span>'
                     f'<div><strong>{shown}</strong><small>{kr if ko else en}</small></div></div>')
    product = '<span class="vcc-session-product">'+escape(snapshot.get('product', ''))+'</span>' if snapshot.get('product') else ''
    note = ('현재 가져온 자료의 수입니다. 검토 완료·규격 적합을 뜻하지 않습니다.' if ko else 'Counts describe imported evidence, not completed review or conformity.') if loaded else ('원문 → 시험 기준 → 배치·시점 비교 → 근거' if ko else 'Source → criteria → batch / time comparison → evidence')
    return '<section class="vcc-session-board"><div class="vcc-session-heading"><h3>'+title+'</h3>'+product+'</div><div class="vcc-session-grid">'+''.join(tiles)+'</div><p class="vcc-session-note">'+note+'</p></section>'
