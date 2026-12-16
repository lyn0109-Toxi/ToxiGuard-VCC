"""Compact document visuals using existing source-linked data only.

Counts describe the imported evidence, never submission completeness or approval.
This presentation module performs no parsing, numeric judgement or source joins.
"""
from collections import Counter
from base64 import b64encode
from html import escape

from ctd_test_catalog import build_test_catalog
from document_data_inventory import TOPICS


STYLE = '''<style>
.ctdv-passport{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:24px;align-items:center;margin:8px 0 22px;padding:22px 25px;border:1px solid #d5e6e1;border-radius:22px;background:linear-gradient(120deg,#f0f8f4,#fff 72%);color:#173d46;overflow:hidden}
.ctdv-kicker{display:flex;gap:8px;align-items:center;font-size:.67rem;letter-spacing:.11em;color:#568078;font-weight:650}.ctdv-kicker i{width:6px;height:6px;border-radius:50%;background:#168a7b}
.ctdv-passport h2{margin:6px 0 9px!important;padding:0!important;font-size:clamp(1.4rem,2.6vw,2rem)!important;color:#173d46;letter-spacing:-.045em;line-height:1.3;overflow-wrap:anywhere}
.ctdv-passport p{font-size:.82rem;color:#55716e;line-height:1.6;margin:0;overflow-wrap:anywhere}
.ctdv-passport-intro{display:flex;gap:15px;align-items:center;min-width:0}.ctdv-passport-copy{min-width:0}.ctdv-companion{width:64px;flex:none}.ctdv-companion .vcc-nora__stage{width:64px!important}.ctdv-companion .vcc-nora__caption{position:absolute!important;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}.ctdv-companion .vcc-nora--compact{gap:0}
.ctdv-empty{display:flex;justify-content:space-between;align-items:center;gap:20px;padding:20px 24px;border:1px solid #d5e6e1;border-radius:20px;background:linear-gradient(120deg,#f0f8f4,#fff);margin:10px 0 20px}.ctdv-empty h2{font-size:1.5rem!important;color:#173d46;margin:6px 0 8px!important;padding:0!important}.ctdv-empty p{font-size:.8rem;line-height:1.7;color:#607b6e;margin:0}.ctdv-empty .ctdv-companion{width:100px}.ctdv-empty .vcc-nora__stage{width:100px!important}.ctdv-workflow{display:flex;gap:7px;flex-wrap:wrap;margin-top:14px}.ctdv-workflow span{display:flex;align-items:center;gap:7px;font-size:.68rem;color:#577e6b;padding:6px 9px;border:1px solid #d8e8dd;border-radius:9px;background:#fff}.ctdv-workflow i{font-style:normal;color:#168a7b;font-size:.6rem;font-weight:700}
.ctdv-tokens{display:flex;gap:6px;flex-wrap:wrap;margin-top:11px}.ctdv-tokens span{font-size:.68rem;border:1px solid #d2e4dd;border-radius:20px;padding:4px 8px;color:#497269;background:#fff}
.ctdv-passport-stats{display:flex;gap:10px}.ctdv-passport-stats>div{min-width:90px;padding:10px 14px;background:#fff;border:1px solid #dbe9e4;border-radius:15px;text-align:center}.ctdv-passport-stats strong{display:block;font-size:1.55rem;color:#176f62;line-height:1.4;font-variant-numeric:tabular-nums}.ctdv-passport-stats small{font-size:.67rem;color:#607c76;white-space:nowrap}
.ctdv-overview{margin:5px 0 20px}.ctdv-overview-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 12px}.ctdv-overview-head h3{font-size:1.02rem!important;color:#214d48;padding:0!important;margin:0!important}.ctdv-overview-head span{font-size:.7rem;color:#74877e}
.ctdv-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.ctdv-card{--tone:#168a7b;position:relative;min-width:0;padding:19px 18px 16px;border:1px solid #dce8e3;border-radius:18px;background:#fff;color:#214d48;overflow:hidden}.ctdv-card:nth-child(3n+2){--tone:#8878b6}.ctdv-card:nth-child(3n+3){--tone:#ad844f}.ctdv-card[data-evidence="not_identified"]{background:#f6f8f6;border-style:dashed;--tone:#a8b7af}
.ctdv-card-head{display:flex;justify-content:space-between;align-items:center;gap:10px}.ctdv-icon{display:grid;place-items:center;width:34px;height:34px;border-radius:11px;background:color-mix(in srgb,var(--tone) 10%,white);color:var(--tone)}.ctdv-icon img{display:block;width:21px;height:21px}.ctdv-state{font-size:.61rem;color:#6a7c74;border:1px solid #e2e9e3;border-radius:20px;padding:3px 7px}
.ctdv-card h4{font-size:.92rem!important;margin:13px 0 4px!important;padding:0!important;letter-spacing:-.02em;color:#244d47}.ctdv-subgroups{color:#7b8b83;font-size:.65rem;min-height:16px;line-height:1.6}.ctdv-count{display:flex;gap:7px;align-items:baseline;margin:13px 0 9px}.ctdv-count strong{font-size:1.65rem;line-height:1;color:var(--tone);font-variant-numeric:tabular-nums}.ctdv-count span{font-size:.66rem;color:#6b8076}.ctdv-source-dots{display:flex;gap:4px;align-items:center;margin:9px 0 12px;min-height:5px}.ctdv-source-dots i{width:18px;height:4px;border-radius:4px;background:var(--tone);opacity:.5}.ctdv-source-dots i.empty{background:#d6ded7;opacity:1}
.ctdv-preview{display:grid;gap:6px;margin-top:11px}.ctdv-preview div{border-left:2px solid color-mix(in srgb,var(--tone) 30%,white);padding-left:8px;font-size:.72rem;line-height:1.6;color:#4a655a;overflow-wrap:anywhere}.ctdv-note{font-size:.68rem;color:#788980;line-height:1.7;margin:12px 0 0}
.ctdv-distribution{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px;margin:12px 0 18px}.ctdv-domain{padding:12px 13px;border:1px solid #dce8e2;border-radius:13px;background:#fff;color:#42675c;min-width:0}.ctdv-domain-top{display:flex;align-items:baseline;justify-content:space-between;gap:8px;font-size:.71rem}.ctdv-domain-top b{font-size:1.05rem;font-variant-numeric:tabular-nums;color:#176f62}.ctdv-domain-track{height:4px;margin-top:10px;border-radius:5px;background:#edf3ee;overflow:hidden}.ctdv-domain-track i{display:block;height:100%;width:var(--amount);border-radius:5px;background:var(--tone,#168a7b);transform-origin:left}
.ctdv-mini-stats{display:flex;gap:9px;flex-wrap:wrap;margin:12px 0 14px}.ctdv-mini-stat{min-width:130px;padding:13px 17px;border:1px solid #dce8e2;border-radius:15px;background:#f7fbf8;flex:1}.ctdv-mini-stat strong{font-size:1.6rem;line-height:1.35;color:#176f62;display:block;font-variant-numeric:tabular-nums}.ctdv-mini-stat span{font-size:.69rem;color:#6c8176}.ctdv-mini-stat[data-tone="review"] strong{color:#9a733c}.ctdv-mini-stat[data-tone="blank"]{border-style:dashed;background:#fcfaf5}.ctdv-mini-stat[data-tone="blank"] strong{color:#9a733c}
@keyframes ctdv-enter{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:translateY(0)}}@keyframes ctdv-draw{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@media(prefers-reduced-motion:no-preference){.ctdv-passport,.ctdv-card,.ctdv-mini-stat{animation:ctdv-enter .42s ease-out both}.ctdv-card:nth-child(2){animation-delay:.04s}.ctdv-card:nth-child(3){animation-delay:.08s}.ctdv-card:nth-child(4){animation-delay:.12s}.ctdv-card:nth-child(5){animation-delay:.16s}.ctdv-card:nth-child(6){animation-delay:.2s}.ctdv-card:nth-child(7){animation-delay:.24s}.ctdv-domain-track i{animation:ctdv-draw .6s ease-out both}.ctdv-card{transition:border-color .2s,box-shadow .2s,transform .2s}.ctdv-card:hover{transform:translateY(-2px);border-color:#b7d6c9;box-shadow:0 7px 18px #173d4609}}
@media(prefers-reduced-motion:reduce){.ctdv-passport,.ctdv-card,.ctdv-mini-stat,.ctdv-domain-track i{animation:none!important;transition:none!important}}
@media(max-width:1000px){.ctdv-passport{grid-template-columns:1fr;gap:15px}.ctdv-passport-stats{justify-content:flex-start}.ctdv-passport-stats>div{flex:1}.ctdv-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:560px){.ctdv-passport{padding:17px 16px;border-radius:17px}.ctdv-passport-intro{gap:10px}.ctdv-companion{width:56px}.ctdv-companion .vcc-nora__stage{width:56px!important}.ctdv-passport-stats{gap:7px}.ctdv-passport-stats>div{padding:8px;min-width:0}.ctdv-passport-stats strong{font-size:1.3rem}.ctdv-passport-stats small{font-size:.62rem}.ctdv-grid{gap:9px}.ctdv-card{padding:14px 12px;border-radius:15px}.ctdv-count strong{font-size:1.4rem}.ctdv-card h4{font-size:.82rem!important}.ctdv-icon{width:29px;height:29px}.ctdv-state{font-size:.56rem;padding:2px 5px}.ctdv-subgroups{font-size:.6rem}.ctdv-preview div{font-size:.66rem}.ctdv-mini-stat{min-width:100px;padding:11px 13px}.ctdv-mini-stat strong{font-size:1.3rem}.ctdv-overview-head span{display:none}}
</style>'''

_ICONS = {
    'product': '<path d="M7 3h10v4H7zM9 7v3l-4 7a3 3 0 0 0 3 4h8a3 3 0 0 0 3-4l-4-7V7M8 15h8"/>',
    'quality': '<path d="M8 3h8v4H8zM7 5H5v16h14V5h-3M8 12l2 2 5-5M8 18h8"/>',
    'equivalence': '<path d="M3 20h18M4 18V5M6 16l4-6 4 2 6-8M6 12l4 2 4-6 6-2"/>',
    'stability': '<path d="M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0M12 8v9M18 7h3M18 11h2"/>',
    'nonclinical': '<path d="M9 3v5a6 6 0 0 0 6 6h3M8 3h5M10 6h3M6 18a7 7 0 0 0 12-4M4 21h16M7 14l3-3"/>',
    'safety': '<path d="M12 3l8 3v6c0 5-8 9-8 9s-8-4-8-9V6zM12 8v5M12 16h.01"/>',
    'other': '<path d="M3 7h7l2 3h9v11H3zM3 7V4h7l2 3M7 14h10M7 17h7"/>',
}


def _t(lang, ko, en): return ko if lang == 'ko' else en


def _short(value, limit=78):
    text = ' '.join(str(value or '').split())
    return text if len(text) <= limit else text[:limit-1] + '…'


def _icon_image(key, tone):
    # st.html sanitises inline SVG nodes. A self-contained image survives that
    # sanitiser; explicit stroke/fill also avoids external currentColor styling.
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           'stroke="'+tone+'" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
           +_ICONS.get(key,_ICONS['other'])+'</svg>')
    uri = 'data:image/svg+xml;base64,'+b64encode(svg.encode('utf-8')).decode('ascii')
    return '<img src="'+uri+'" alt="" aria-hidden="true" width="21" height="21"/>'


def category_cards(overview, lang='ko'):
    """One card per requested review domain, preserving explicit scope labels."""
    cards = []
    for index, item in enumerate(overview.get('categories', [])):
        identified = item.get('status') != 'not_identified'
        background = item.get('evidence_level') == 'quality_narrative'
        state = _t(lang,'관련 서술','Related discussion') if background else _t(lang,'근거 연결','Source linked') if identified else _t(lang,'미식별','Not identified')
        count = len(item.get('sources', []))
        tone = ('#168a7b','#8878b6','#ad844f')[index%3] if identified else '#a8b7af'
        facts = list(item.get('facts') or item.get('identified_subgroups') or [])
        if background:
            facts = [_t(lang,'품질·제제개발 내 설명','Discussion within quality/development content')]
        if not identified:
            facts = [_t(lang,'분석한 범위에서 미식별','Unidentified in the analysed input')]
        previews = ''.join('<div>'+escape(_short(fact))+'</div>' for fact in facts[:2])
        dots = ''.join('<i></i>' for _ in range(min(count, 6))) or '<i class="empty"></i>'
        cards.append('<article class="ctdv-card" data-category="'+escape(item.get('key',''))+'" data-evidence="'+escape(item.get('status','not_identified'))+'" data-source-count="'+str(count)+'">'
                     '<div class="ctdv-card-head"><span class="ctdv-icon" aria-hidden="true">'+_icon_image(item.get('key'),tone)+'</span><span class="ctdv-state">'+escape(state)+'</span></div>'
                     '<h4>'+escape(item.get('title',''))+'</h4><div class="ctdv-subgroups">'+escape(' · '.join(item.get('subgroups',[])))+'</div>'
                     '<div class="ctdv-count"><strong>'+str(count)+'</strong><span>'+_t(lang,'근거 위치','Source locations')+'</span></div>'
                     '<div class="ctdv-source-dots" aria-hidden="true">'+dots+'</div><div class="ctdv-preview">'+previews+'</div></article>')
    label = _t(lang,'문서 핵심 요약 7개 항목','Seven-category document overview')
    return STYLE+'<section class="ctdv-overview" aria-label="'+label+'"><div class="ctdv-overview-head"><h3>'+escape(overview.get('title',''))+'</h3><span>'+_t(lang,'문서 인사이트','DOCUMENT INSIGHTS')+'</span></div><div class="ctdv-grid">'+''.join(cards)+'</div><p class="ctdv-note">'+_t(lang,'숫자는 연결된 근거 위치 수입니다. 시험 수·자료 충족률·승인 가능성을 뜻하지 않습니다. 전체 요약과 원문 위치는 아래 상세에서 확인하세요.','Counts describe linked source locations, not study counts, completeness or approval likelihood. Full summaries and source locations remain in the details below.')+'</p></section>'


def review_passport(overview, report, quality, lang='ko', *, animate=True, compact=False):
    from nora_character import nora_companion_html
    stats = ((len(report.get('documents',[])),_t(lang,'문서','Documents')),
             (len(build_test_catalog(quality.get('controls',[]))),_t(lang,'시험 항목','Test items')),
             (len(quality.get('controls',[])),_t(lang,'관리 기록','Control records')))
    tokens = []
    for key in ('strength','dosage_form','route'):
        values = list(dict.fromkeys(str(v.get('value')) for v in quality.get('identity',{}).get(key,[]) if v.get('value')))
        if values: tokens.append('<span>'+escape(_short(' / '.join(values),60))+'</span>')
    character=nora_companion_html(lang,state='review',compact=True,caption='',animate=animate)
    if compact:
        return STYLE+'<style>.ctdv-passport-slim{display:flex;align-items:center;gap:10px;padding:9px 14px;border:1px solid #dce8e4;border-radius:16px;margin:5px 0 14px;background:linear-gradient(115deg,#f0f7f3,#f7fafc);color:#27545a}.ctdv-passport-slim .vcc-nora__stage{width:42px}.ctdv-passport-slim .vcc-nora__caption{display:none}.ctdv-passport-slim h2{font-size:19px!important;margin:0!important;padding:0!important;overflow-wrap:anywhere}.ctdv-passport-slim small{color:#79908a;font-size:10px}.ctdv-passport-slim>span{margin-left:auto;color:#6f8c85;font-size:11px;white-space:nowrap}</style><section class="ctdv-passport-slim" aria-label="'+_t(lang,'문서 검토 현황','Document review snapshot')+'">'+character+'<div><small>VCC / QUALITY</small><h2>'+escape(_short(overview.get('title',''),100))+'</h2></div><span>'+str(stats[0][0])+' '+_t(lang,'문서','docs')+' · '+str(stats[2][0])+' '+_t(lang,'기재값','records')+'</span></section>'
    return STYLE+'<section class="ctdv-passport" aria-label="'+_t(lang,'문서 검토 현황','Document review snapshot')+'"><div class="ctdv-passport-intro"><div class="ctdv-companion">'+character+'</div><div class="ctdv-passport-copy"><div class="ctdv-kicker"><i></i> VCC / CTD READING DESK</div><h2>'+escape(overview.get('title',''))+'</h2><p>'+escape(overview.get('intro',''))+'</p><div class="ctdv-tokens">'+''.join(tokens)+'</div></div></div><div class="ctdv-passport-stats">'+''.join('<div><strong>'+str(count)+'</strong><small>'+label+'</small></div>' for count,label in stats)+'</div></section>'


def empty_review_header(lang='ko', *, animate=True):
    from nora_character import nora_companion_html
    character=nora_companion_html(lang,state='idle',compact=True,caption='',animate=animate)
    steps=(_t(lang,'본문·표 추출','Extract text and tables'),_t(lang,'품질 통계·위험 검토','Review quality and risks'),_t(lang,'원문·후속 조치 확인','Verify and follow up'))
    return STYLE+'<header class="ctdv-empty"><div><div class="ctdv-kicker"><i></i> VCC / CTD · CTA · IB</div><h2>'+_t(lang,'문서 검증·위험 사전 경고','Document review and early warnings')+'</h2><p>'+_t(lang,'CTD의 배치·안정성 통계와 CTA의 참여자 배정·방문·통계 분석 계획을 확인하세요. 원문 수치와 ML이 선별한 위험 문구를 함께 검토할 수 있습니다.','Review CTD batch and stability data or CTA allocation, visits and planned analyses. Check source values alongside text flagged by ML.')+'</p><div class="ctdv-workflow">'+''.join('<span><i>'+str(index+1).zfill(2)+'</i>'+step+'</span>' for index,step in enumerate(steps))+'</div></div><div class="ctdv-companion">'+character+'</div></header>'


def field_distribution(facts, lang='ko'):
    """Scale category bars against the largest count; no completeness percent."""
    counts = Counter(f.get('category','other') for f in facts)
    if not counts: return ''
    maximum = max(counts.values())
    tones = ('#168a7b','#8878b6','#b08c54','#4a8da3')
    cells = []
    for index, (key,count) in enumerate(counts.items()):
        label = TOPICS.get(key,(_t(lang,'기타','Other'),)*2)[lang != 'ko']
        cells.append('<div class="ctdv-domain" data-domain="'+escape(key)+'" data-count="'+str(count)+'"><div class="ctdv-domain-top"><span>'+escape(label)+'</span><b>'+str(count)+'</b></div><div class="ctdv-domain-track" aria-hidden="true"><i style="--amount:'+f'{100*count/maximum:.4f}'+'%;--tone:'+tones[index%len(tones)]+'"></i></div></div>')
    return STYLE+'<div class="ctdv-distribution" aria-label="'+_t(lang,'선택 범위의 추출 필드 분포','Extracted fields by category in the selected scope')+'">'+''.join(cells)+'</div>'


def mini_stats(stats, lang='ko'):
    """Render literal integer counts with explicit units supplied by callers."""
    return STYLE+'<div class="ctdv-mini-stats">'+''.join('<div class="ctdv-mini-stat" data-tone="'+escape(tone)+'"><strong>'+str(int(count))+'</strong><span>'+escape(label)+'</span></div>' for count,label,tone in stats)+'</div>'
