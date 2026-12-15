"""Compact information views over source-scoped summary facts, without verdicts."""
from html import escape

STYLE = '''<style>
.vcc-summary{--sum-ink:#173e40;--sum-muted:#6a817b;--sum-line:#dce7df;color:var(--sum-ink);margin:10px 0 20px}
.vcc-summary-head{display:flex;justify-content:space-between;align-items:baseline;gap:15px;margin:10px 0}
.vcc-summary-head h3{font-size:19px!important;line-height:1.4!important;margin:0!important;padding:0!important;letter-spacing:-.035em}
.vcc-summary-head small{font-size:11px;color:var(--sum-muted)}
.vcc-summary-prose{font-size:14px;line-height:1.8;color:inherit;white-space:pre-line;overflow-wrap:anywhere;margin:10px 0}
.vcc-summary-rows{border:1px solid var(--sum-line);border-radius:15px;overflow:hidden;background:#fbfdf9}
.vcc-summary-row{display:grid;grid-template-columns:minmax(120px,22%) minmax(0,1fr);gap:18px;padding:13px 17px;border-bottom:1px solid var(--sum-line);animation:vcc-summary-enter .36s ease-out 1 both;animation-delay:var(--delay,0ms)}
.vcc-summary-row:last-child{border-bottom:0}.vcc-summary-row h4{font-size:12px!important;line-height:1.65!important;margin:0!important;padding:0!important;color:#56736c}
.vcc-summary-value{font-size:14px;line-height:1.7;white-space:pre-wrap;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}
.vcc-summary-meta{display:flex;flex-wrap:wrap;gap:6px;margin-top:7px;color:var(--sum-muted);font-size:10px;line-height:1.5}
.vcc-summary-tag{padding:2px 6px;background:#eaf1e9;border-radius:4px;color:#4b7163}.vcc-summary-tag.plan{background:#eeeaf7;color:#79628e}.vcc-summary-tag.review{background:#f4eddf;color:#94713d}
.vcc-summary-sourceflow{display:grid;grid-template-columns:minmax(0,1fr) 40px minmax(0,1.3fr) 40px minmax(0,1fr);align-items:stretch;gap:8px;margin:15px 0}
.vcc-summary-node{padding:13px 14px;border-radius:10px;border:1px solid var(--sum-line);background:#f5f8f1;min-width:0;overflow-wrap:anywhere;font-size:12px;line-height:1.7}.vcc-summary-node small{display:block;color:var(--sum-muted);font-size:10px;margin-bottom:5px}
.vcc-summary-route{height:2px;align-self:center;background:repeating-linear-gradient(90deg,#a1c5b7 0 5px,transparent 5px 9px);background-size:18px;animation:vcc-summary-route 1.8s ease-out 1 both;position:relative}.vcc-summary-route:after{content:'›';position:absolute;right:-2px;top:-13px;font-size:20px;color:#76a18f}
.vcc-summary[data-motion=false] *{animation:none!important}.vcc-summary-empty{border-left:3px solid #c8d7c8;padding:10px 14px;color:var(--sum-muted);font-size:13px}
@keyframes vcc-summary-enter{from{opacity:.3;transform:translateY(4px)}to{opacity:1;transform:none}}@keyframes vcc-summary-route{from{background-position:-36px;opacity:.3}to{background-position:0;opacity:1}}
@media(prefers-reduced-motion:reduce){.vcc-summary *{animation:none!important}}
@media(max-width:640px){.vcc-summary-row{grid-template-columns:1fr;gap:4px;padding:12px}.vcc-summary-sourceflow{grid-template-columns:1fr;gap:5px}.vcc-summary-route{display:none}.vcc-summary-head{display:block}}
</style>'''


def text(value):
    return '' if value is None else str(value)


def context_label(value, lang='ko'):
    names={
        'source_statement':('문서 기재','Source statement'), 'document_statement':('문서 기재','Source statement'),
        'reported_result':('기재 결과 · 적용성 확인','Reported result · scope review'),
        'reported_statement':('결과 관련 기재','Result-related statement'),
        'planned':('계획·예정','Planned'), 'planned_as_stated':('계획·예정','Planned'),
        'not_reported_as_stated':('미실시·미제공 기재','Not performed / unavailable as stated'),
        'literature':('문헌·인용','Literature'), 'literature_or_citation':('문헌·인용','Literature'),
        'document_stated':('문서에 기재된 기간','Document-stated duration'),
    }
    return names.get(text(value),names['source_statement'])[lang!='ko']


def entity_label(value, lang='ko'):
    return {'substance':('원료','Drug substance'),'product':('완제','Drug product'),
            'unassigned':('대상 범위 확인','Scope needs review')}.get(text(value),('',''))[lang!='ko']


def fact_rows_html(facts, lang='ko', *, title='', animate=True, limit=6):
    e=lambda v:escape(text(v),quote=True)
    rows=[]
    for index,fact in enumerate(facts[:limit]):
        label=fact.get('label') or fact.get('label_ko' if lang=='ko' else 'label_en') or fact.get('kind','')
        value=fact.get('display_value') or (fact.get('value') if fact.get('value') not in (None,'') else fact.get('text',''))
        state=fact.get('statement_state',fact.get('state','source_statement'))
        entity=entity_label(fact.get('entity'),lang)
        tags=('<span class="vcc-summary-tag">'+e(entity)+'</span>') if entity else ''
        cls='plan' if state in {'planned','planned_as_stated'} else ''
        tags+='<span class="vcc-summary-tag '+cls+'">'+e(context_label(state,lang))+'</span>'
        if fact.get('verification_required') or fact.get('ocr_unverified'):
            tags+='<span class="vcc-summary-tag review">'+('OCR 원문 확인' if lang=='ko' else 'Verify OCR')+'</span>'
        origin=' · '.join(text(fact.get(k)) for k in ('document_name','location') if fact.get(k))
        rows.append('<div class="vcc-summary-row" data-fact="'+e(fact.get('id',''))+'" style="--delay:'+str(index*35)+'ms"><h4>'+e(label)+'</h4><div><div class="vcc-summary-value">'+e(value)+'</div><div class="vcc-summary-meta">'+tags+'<span>'+e(origin)+'</span></div></div></div>')
    heading='<div class="vcc-summary-head"><h3>'+e(title)+'</h3><small>'+('문서 기재와 근거 위치' if lang=='ko' else 'Source facts and locations')+'</small></div>' if title else ''
    body='<div class="vcc-summary-rows">'+''.join(rows)+'</div>' if rows else '<div class="vcc-summary-empty">'+('읽은 범위에서 요약할 구조화 정보를 확인하지 못했습니다.' if lang=='ko' else 'No structured summary facts were identified in the read scope.')+'</div>'
    return STYLE+'<section class="vcc-summary" data-motion="'+str(bool(animate)).lower()+'">'+heading+body+'</section>'


def source_flow_html(fact,lang='ko',*,animate=True):
    e=lambda v:escape(text(v),quote=True)
    state=context_label(fact.get('statement_state',fact.get('state')),lang)
    origin=' · '.join(text(fact.get(k)) for k in ('document_name','section_code','location') if fact.get(k))
    value=fact.get('value') if fact.get('value') not in (None,'') else fact.get('text','')
    nodes=[('근거 위치' if lang=='ko' else 'Source location',origin),
           (fact.get('label') or fact.get('label_ko' if lang=='ko' else 'label_en') or ('추출 정보' if lang=='ko' else 'Summary fact'),value),
           ('정보의 범위' if lang=='ko' else 'Statement context',state)]
    body='<div class="vcc-summary-route" aria-hidden="true"></div>'.join('<div class="vcc-summary-node"><small>'+e(label)+'</small>'+e(value)+'</div>' for label,value in nodes)
    return STYLE+'<section class="vcc-summary" data-motion="'+str(bool(animate)).lower()+'"><div class="vcc-summary-sourceflow">'+body+'</div></section>'
