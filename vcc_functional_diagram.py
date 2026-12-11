"""A source-free map of VCC's actual review functions."""
from base64 import b64encode
from html import escape


def diagram_svg(lang: str = "ko", animated: bool = True) -> str:
    ko = lang == "ko"
    titles = ("자료 입력", "문서 구조화", "분야별 검토", "비교·원인 조사", "검토 결과") if ko else (
        "Inputs", "Structure", "Review", "Investigate", "Outputs")
    details = (
        ("CTD · 기시법 · IB", "PDF · DOCX · TXT", "Excel 셀 블록", "성분·제품명 / 직접 입력"),
        ("제품·성분 식별", "문서 순서·섹션 요약", "기준·결과·시험 정보", "독성·보완 근거 정리"),
        ("원료 ↔ 완제품 기준", "배치·시점 결과", "분석법·밸리데이션", "전임상 독성·해결 근거"),
        ("두 문서의 차이 비교", "원문 위치·조건 확인", "가설 → 검증 → 영향", "검토자 확인·기록"),
        ("요약·비주얼 데이터", "RA 검토 메모", "JSON · Excel 내보내기", "누락·추가자료 요청"),
    ) if ko else (
        ("CTD / methods / IB", "PDF / DOCX / TXT", "Excel cell ranges", "Names / direct input"),
        ("Product / ingredient", "Sections in source order", "Criteria / results / studies", "Toxicology / issues"),
        ("API / product criteria", "Batches / time points", "Methods / validation", "Toxicology / issues"),
        ("Compare documents", "Source / context check", "Hypotheses / checks", "Impact / review record"),
        ("Summaries / visual data", "RA review memo", "JSON / Excel exports", "Gaps / information requests"),
    )
    groups = []
    for index, (title, lines) in enumerate(zip(titles, details)):
        x = 30 + index * 234
        rows = ''.join(f'<text x="{x+20}" y="{254+i*44}" class="detail">{escape(line)}</text>' for i, line in enumerate(lines))
        groups.append(f'<g class="stage" style="--delay:{index*90}ms"><rect x="{x}" y="150" width="214" height="280" rx="15" class="panel"/>'
                      f'<text x="{x+20}" y="188" class="number">0{index+1}</text>'
                      f'<text x="{x+20}" y="221" class="label">{escape(title)}</text>{rows}</g>')
    links = ''.join(f'<path class="link forward" d="M{244+i*234} 290h20" marker-end="url(#arrow)"/>' for i in range(4))
    title = "VCC Functional diagram"
    subtitle = "자료에서 판단 근거까지, 하나의 검토 흐름" if ko else "One review flow, from source documents to evidence"
    trace = "공통 근거 연결 · 문서 / 쪽 / 표 / 행 / 셀 + 배치 / 판본 / 단위 / 환산 기준" if ko else "Shared provenance: document / page / table / row / cell + batch / version / unit / basis"
    feedback = "미해결 차이·누락 → 추가자료·재확인" if ko else "Unresolved differences / gaps → request and recheck"
    note = "출처와 공란을 유지하고, 검토자가 근거와 원인을 확인합니다." if ko else "Sources and blanks are preserved. Reviewers verify evidence and causes."
    motion = '''@media(prefers-reduced-motion:no-preference){.stage{animation:arrive .32s var(--delay) ease-out backwards}.forward{stroke-dasharray:30;animation:connect-short .36s .45s ease-out backwards}.trace-line{stroke-dasharray:1100;animation:connect .65s .5s ease-out backwards}}''' if animated else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 680" width="1200" height="680" role="img" aria-labelledby="title desc">
<title id="title">{title}</title><desc id="desc">{escape(subtitle)}. {escape(' → '.join(titles))}. {escape(note)}</desc>
<defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0L7 3.5L0 7" fill="#638d91"/></marker></defs>
<style>text{{font-family:system-ui,-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif}}.panel{{fill:#fff;stroke:#d5e3e5}}.label{{fill:#193e49;font-size:21px;font-weight:650}}.number{{fill:#137c73;font-size:16px;font-weight:600}}.detail{{fill:#42616a;font-size:16px}}.link{{fill:none;stroke:#638d91;stroke-width:1.5}}.trace-line{{fill:none;stroke:#177e75;stroke-width:2}}@keyframes arrive{{from{{opacity:.3;transform:translateY(8px)}}to{{opacity:1;transform:translateY(0)}}}}@keyframes connect{{from{{stroke-dashoffset:1100}}to{{stroke-dashoffset:0}}}}@keyframes connect-short{{from{{stroke-dashoffset:30}}to{{stroke-dashoffset:0}}}}{motion}</style>
<rect width="1200" height="680" fill="#f5f9f9"/>
<text x="30" y="55" fill="#193e49" font-size="30" font-weight="650">{title}</text>
<text x="30" y="91" fill="#526d76" font-size="18">{escape(subtitle)}</text>
{links}{''.join(groups)}
<path class="trace-line" d="M50 475H1150"/>
<text x="600" y="509" text-anchor="middle" fill="#226b66" font-size="17">{escape(trace)}</text>
<path d="M1090 540v35H110v-35" class="link" stroke-dasharray="5 5" marker-end="url(#arrow)"/>
<rect x="350" y="557" width="500" height="34" rx="6" fill="#f5f9f9"/>
<text x="600" y="580" text-anchor="middle" fill="#526d76" font-size="17">{escape(feedback)}</text>
<text x="600" y="637" text-anchor="middle" fill="#526d76" font-size="16">{escape(note)}</text>
</svg>'''


def diagram_html(lang: str = "ko", *, animated: bool = True) -> str:
    uri = "data:image/svg+xml;base64," + b64encode(diagram_svg(lang, animated=animated).encode()).decode("ascii")
    label = "VCC 기능 흐름: 입력, 구조화, 분야별 검토, 원인 조사, 결과와 재확인" if lang == "ko" else "VCC functional flow from inputs through review to outputs and recheck"
    return ('<div class="vcc-functional-diagram" style="overflow-x:auto">'
            f'<img src="{uri}" alt="{escape(label)}" style="display:block;width:100%;min-width:720px;height:auto;border-radius:12px"/></div>')
