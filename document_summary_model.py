"""Concrete reading facts with field-level provenance and document-local scope.

This display projection does not calculate study outcomes or infer missing
submission requirements. Typed records are preferred over literal prose. A
condition mention, a plan and a reported observation remain different facts.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re

BUILD = 'document-summary-facts-2026-12-14.1'
MAX_SECTIONS = 2000
MAX_LINES = 4000
MAX_SECTION_CHARS = 120_000
MAX_DETAILS = 4000
MAX_VALUE = 4000
MAX_DISPLAY = 240
_BAD = re.compile(r'<\s*/?\s*[A-Za-z][^>]*>|!?\[[^]]*\]\(|https?://|javascript:', re.I)
_PLAN = re.compile(r'\b(?:planned|proposed|will|shall|intended|aims?|objectives?|to be (?:performed|conducted))\b|계획|예정|목표|하고자', re.I)
_ABSENT = re.compile(r'\bnot (?:yet )?(?:conducted|performed|reported|available|provided|submitted|determined)\b|미실시|미수행|미제공|미기재|미확정|자료\s*없', re.I)
_LITERATURE = re.compile(r'\bliterature\b|published (?:studies|data)|문헌|선행\s*(?:연구|시험)', re.I)
_NUM = r'\d+(?:\.\d+)?'
_DOSE = re.compile(rf'{_NUM}(?:\s*[/–-]\s*{_NUM})?\s*(?:mg|µg|μg|ug|ng|g)\s*/\s*kg(?:\s*/\s*(?:day|d))?', re.I)
_DURATION = re.compile(rf'(?<![\w.-]){_NUM}\s*[- ]?\s*(?:months?|years?|weeks?|days?|개월|개\s*월|년|주|일)(?![A-Za-z가-힣])', re.I)
_CONDITION = re.compile(rf'[−-]?{_NUM}(?:\s*±\s*{_NUM})?\s*(?:°\s*C|℃)(?:\s*[/,]\s*{_NUM}(?:\s*±\s*{_NUM})?\s*%\s*R\.?H\.?)?', re.I)
_SCOPE_LABEL = {'substance': ('원료', 'Substance'), 'product': ('완제', 'Product'), 'unassigned': ('대상 범위 미확인', 'Entity unconfirmed')}
_SAFETY_CONTENT = re.compile(r'투여하지|복용하지|사용하지|초과.{0,25}(?:투여|사용)|금기|모니터|관찰|검사|중단|중지|이상반응|부작용|상호작용|임부|수유|contraindicat|must not|should not|do not|monitor|discontinu|stopping|adverse (?:events?|reactions?)|interaction|pregnan|breast.?feed',re.I)
_FIELDS = (
    ('product','product_name','제품명','Product name',r'product name|제품명|품목명|제제명|의약품명'),
    ('product','ingredient','주성분','Active ingredient',r'active (?:ingredient|substance)|주성분|유효성분|성분명'),
    ('product','dosage_form','제형','Dosage form',r'dosage form|제형'),
    ('product','strength','표시 함량','Strength',r'strength|label claim|표시량|표시\s*함량'),
    ('product','route','투여경로','Route',r'route of administration|투여경로'),
    ('product','manufacturer','제조원 기재','Stated manufacturer',r'manufacturer|manufacturing site|제조원|제조소'),
    ('quality','method_id','시험법 번호','Method identifier',r'(?:analytical )?method (?:id|no\.?|number)|시험법\s*번호|분석법\s*번호'),
    ('quality','method_version','시험법 판본','Method version',r'(?:analytical )?method version|시험법\s*(?:판본|버전)'),
    ('quality','column','컬럼','Column',r'(?:chromatographic )?column|컬럼|칼럼'),
    ('quality','mobile_phase','이동상','Mobile phase',r'mobile phase(?: [AB])?|이동상(?: [AB])?'),
    ('quality','detection','검출','Detection',r'detection|detector|wavelength|검출기|검출\s*파장|파장'),
    ('quality','flow_rate','유량','Flow rate',r'flow rate|유량'),
    ('quality','injection_volume','주입량','Injection volume',r'injection volume|주입량'),
    ('quality','sample_preparation','검액 조제','Sample preparation',r'sample preparation|검액\s*조제|검액의\s*조제'),
    ('quality','dissolution_medium','용출 매질','Dissolution medium',r'dissolution medium|용출액|용출\s*매질'),
    ('quality','dissolution_apparatus','용출 장치','Dissolution apparatus',r'dissolution apparatus|용출\s*장치'),
    ('stability','storage','보관조건','Storage condition',r'storage(?: conditions?)?|보관\s*조건|저장\s*조건'),
    ('stability','shelf_life','문서 기재 사용기간','Document-stated shelf life',r'shelf[ -]?life|사용\s*기간|유효\s*기간'),
    ('stability','retest','문서 기재 재시험기간','Document-stated retest period',r're[ -]?test(?: period)?|재시험\s*기간'),
    ('other','packaging','용기·포장','Container / packaging',r'container(?: closure)?(?: system)?|packaging|용기|포장'),
    ('other','batch_size','배치 크기','Batch size',r'batch size|배치\s*크기|제조\s*단위'),
    ('other','manufacturing_process','제조공정','Manufacturing process',r'manufacturing process|제조\s*공정|제조\s*방법'),
)
_FIELD_RE = [(cat,key,ko,en,re.compile(r'^\s*(?:'+aliases+r')\s*[:：=\t]\s*(.+?)\s*$',re.I)) for cat,key,ko,en,aliases in _FIELDS]
_EXPECTED = {
    'product': [('product_name','제품명','Product name'),('ingredient','주성분·역할','Active ingredient and role'),('composition','성분별 조성·분량','Component amounts'),('dosage_form','제형','Dosage form')],
    'quality': [('criterion','시험별 기준','Per-test criteria'),('method','시험방법·조건','Method and conditions'),('reported_result','배치·시료 시험결과','Batch/sample results')],
    'equivalence': [('study','생동/비교용출 시험 식별','BE/comparative dissolution study'),('comparison_conditions','시험/대조·조건','Test/reference and conditions'),('equivalence_result','기재 결과·신뢰구간/f2','Reported result / CI / f2')],
    'stability': [('storage','보관조건·대상','Condition and entity'),('duration','시험기간·시점','Study duration / timepoint'),('stability_result','배치별 관측값','Batch observations'),('shelf_life','기재 사용기간','Stated shelf life')],
    'nonclinical': [('study','시험 식별·종류','Study identity/type'),('species','동물종·투여경로','Species / route'),('doses','용량·기간','Doses / duration'),('noael','NOAEL 기재','Stated NOAEL'),('findings','독성·회복 소견','Findings / recovery')],
    'safety': [('safety_statement','구체적 경고·이상반응','Specific warning/adverse event'),('safety_monitoring','관찰·모니터링 계획','Safety monitoring')],
    'other': [('manufacturing_process','제조공정','Manufacturing process'),('packaging','포장·용기','Packaging'),('study_plan','임상 시험계획','Clinical study plan'),('resolution','이슈·조치·보완근거','Issue/action/support')],
}


def _t(lang, ko, en):
    return ko if lang == 'ko' else en


def _short(value, maximum=MAX_VALUE):
    if value is None or isinstance(value,(dict,list,tuple,bool)):
        return ''
    value=re.sub(r'\s+',' ',str(value)).strip()
    return value if value and len(value)<=maximum and not _BAD.search(value) and not any(ord(c)<32 for c in value) else ''


def _display(value):
    """Choose whole short clauses; never clip a condition or its negation."""
    if len(value)<=MAX_DISPLAY:return value
    parts=[p.strip() for p in re.split(r'[;；]\s*|\n+',value) if p.strip()]
    chosen=[]
    for part in parts:
        if len(' · '.join(chosen+[part]))<=MAX_DISPLAY-35:chosen.append(part)
        else:break
    return (' · '.join(chosen)+' · '+str(len(parts)-len(chosen))+'개 상세 구문') if chosen else '상세 기재내용 '+str(len(value))+'자 · 전체 값 확인'


def _ocr(item):
    todo=[item];seen=set()
    while todo and len(seen)<1000:
        v=todo.pop()
        if id(v) in seen:continue
        seen.add(id(v))
        if isinstance(v,dict):
            if v.get('ocr') is True or v.get('ocr_unverified') is True or v.get('verification')=='ocr_unverified' or str(v.get('text_mode','')).startswith('ocr'):return True
            todo.extend(x for k,x in v.items() if k!='ocr_words' and isinstance(x,(dict,list)))
        elif isinstance(v,list):todo.extend(x for x in v if isinstance(x,(dict,list)))
    return False


def _source(section, item=None):
    item=item or {}
    return {'document_id':item.get('document_id') or section.get('document_id',''),
            'document_name':item.get('document_name') or section.get('document_name',''),
            'section_id':item.get('section_id') or section.get('id',''),
            'section_code':_short(item.get('section_code') or section.get('code',''),100),
            'location':item.get('location') or section.get('location',''),
            'source_ref':deepcopy(item.get('source_ref') or section.get('source_ref',{}))}


def _entity(section, item=None, context=''):
    item=item or {}
    entity=item.get('entity')
    if entity in {'substance','product'}:
        return entity
    if item.get('entity_role') in {'reference_standard','reagent','excipient','packaging'}:
        return 'unassigned'
    api=bool(re.search(r'\b(?:drug substance|active substance|API)\b|원료의약품',context,re.I))
    dp=bool(re.search(r'\b(?:drug product|finished (?:medicinal )?product|tablets?)\b|완제의약품|완제품',context,re.I))
    if api != dp:
        return 'substance' if api else 'product'
    if api and dp:
        return 'unassigned'
    title=str(section.get('title',''))
    if re.search(r'active ingredients?|drug substances?|원료의약품',title,re.I):return 'substance'
    code=section.get('code','')
    if re.match(r'^(?:3\.2|2\.3)\.S(?:\.|$)',code,re.I):return 'substance'
    if re.match(r'^(?:3\.2|2\.3)\.P(?:\.|$)',code,re.I):return 'product'
    scope=section.get('quality_scope',{})
    if isinstance(scope,dict) and scope.get('status')=='explicit_heading' and scope.get('entity') in {'substance','product'}:
        return scope['entity']
    return 'unassigned'


def _state(text, explicit=''):
    if explicit in {'planned_as_stated','planned'}:return 'planned'
    if explicit in {'not_reported_as_stated','not_provided'} or _ABSENT.search(text):return 'not_reported_as_stated'
    if _PLAN.search(text):return 'planned'
    if explicit in {'literature_or_citation','literature'} or _LITERATURE.search(text):return 'literature'
    return 'source_statement'


def _lines(section):
    sources=section.get('line_sources') or section.get('source_units')
    if not isinstance(sources,list) or not sources:
        sources=[{'text':section.get('text',''),'location':section.get('location',''),'source_ref':section.get('source_ref',{})}]
    rows=[];chars=0
    for source in sources[:MAX_LINES]:
        if not isinstance(source,dict) or source.get('complete') is False:continue
        raw=str(source.get('text',''))
        if chars+len(raw)>MAX_SECTION_CHARS:break
        chars+=len(raw)
        lines=raw.splitlines()
        for i,line in enumerate(lines):
            if i==len(lines)-1 and (source.get('trailing_line_incomplete') or source.get('truncated') and source.get('complete') is not True) and not raw.endswith(('\n','\r')):continue
            if line.strip():rows.append({'text':line.strip(),**_source(section,source)})
            if len(rows)>=MAX_LINES:return rows
    return rows


def _fact(category, kind, label, value, section, item=None, *, entity=None, state=None, fields=None):
    raw='' if value is None or isinstance(value,(dict,list,tuple,bool)) else re.sub(r'\s+',' ',str(value)).strip()
    omitted=len(raw)>MAX_VALUE
    value=raw if raw and not re.search(r'<\s*/?\s*[A-Za-z][^>]*>',raw) and not any(ord(c)<32 for c in raw) and not omitted else ''
    label=_short(label,160)
    if (not value and not omitted) or not label:return None
    item=item or {}
    if item.get('complete') is False or item.get('evidence_ref',{}).get('row_complete') is False or item.get('reason') in {'truncated_source_row','truncated_table_header','possible_wrapped_layout_cell'}:return None
    source=_source(section,item)
    target=entity or _entity(section,item)
    display=_display(value) if not omitted else '상세값 상한 초과 · 원문 근거 확인 ('+str(len(raw))+'자)'
    if kind=='product_name' and len(value)>MAX_DISPLAY:
        short_name=re.match(r'^([^()]{1,100})\s*\(',value)
        if short_name:display=short_name[1].strip()+' · 상세 명칭은 전체 값 확인'
    field={'category':category,'kind':kind,'label':label,'value':value,'display_value':display,'text':label+' · '+display,
           'entity':target,'statement_state':state or _state(value,item.get('state','')),**source,
           'verification_required':bool(item.get('verification_required') or _ocr(item) or _ocr(source['source_ref']))}
    for context_key in ('context_refs','header_evidence','context_evidence','declared_unit','source_label','result_source_ref','criterion_source_ref','method_source_ref'):
        if item.get(context_key) not in (None,'',[],{}):field[context_key]=deepcopy(item[context_key])
    if fields:field.update({k:('' if isinstance(v,str) and _BAD.search(v) else deepcopy(v)) for k,v in fields.items()})
    if omitted:field.update(value_omitted=True,omitted_characters=len(raw),omission_reason='field_display_bound')
    if field['verification_required'] and 'comparison' in field:field['comparison']='unassessed'
    token=json.dumps([category,kind,label,value,target,source,field['statement_state']],sort_keys=True,ensure_ascii=False,default=str)
    field['id']='dsf_'+sha256(token.encode()).hexdigest()[:20]
    return field


def _reading_facts(section, lang):
    result=[];rows=_lines(section)
    code=section.get('code','');title=str(section.get('title',''))
    for i,row in enumerate(rows):
        text=row['text'];entity=_entity(section,context=text)
        for cat,key,ko,en,pattern in _FIELD_RE:
            match=pattern.fullmatch(text)
            if match:
                if key in {'storage','shelf_life','retest'} and not (_CONDITION.search(match[1]) or _DURATION.search(match[1])):
                    continue
                result.append(_fact(cat,key,_t(lang,ko,en),match[1],section,row,entity=entity,
                                    state='document_stated' if key in {'shelf_life','retest'} else _state(text)))
        # Section-backed condition and duration mentions stay joined with their
        # entity and study type. They are not observations or shelf-life claims.
        stable_heading=bool(re.match(r'^(?:3\.2|2\.3)\.(?:S\.7|P\.8)(?:\.|$)',code,re.I) or re.search(r'stability|안정성',title,re.I))
        stable_line=bool(re.search(r'stability|long[ -]?term\s+(?:storage|stud(?:y|ies)|testing)|accelerated\s+(?:storage|stud(?:y|ies)|testing)|stress (?:test|stud)|forced degradation|shelf[ -]?life|retest|안정성|장기\s*(?:보존|저장|안정성|시험)|가속\s*(?:보존|안정성|시험)|가혹\s*(?:보존|안정성|시험)|재시험|유효기간',text,re.I))
        nonstorage=bool(re.search(r'igniti|furnace|ash|residue on ignition|강열|회화|건조감량|융점|melting point',title+' '+text,re.I))
        if (stable_heading or stable_line) and not nonstorage:
            conditions=[m.group() for m in _CONDITION.finditer(text)]
            durations=[m.group() for m in _DURATION.finditer(text)]
            types=[_t(lang,ko,en) for ko,en,p in [('장기','Long-term',r'long[ -]?term|장기'),('가속','Accelerated',r'accelerated|가속'),('가혹','Stress',r'stress|forced degradation|가혹|강제분해')] if re.search(p,text+' '+title,re.I)]
            scope=_SCOPE_LABEL[entity][0 if lang=='ko' else 1]
            if conditions:
                # A following line is used only when a duration stands alone,
                # on the same physical page/paragraph, without another scope.
                nextrow=rows[i+1] if i+1<len(rows) else None
                if not durations and nextrow and _DURATION.fullmatch(nextrow['text']) and nextrow['source_ref'].get('page')==row['source_ref'].get('page'):
                    durations=[nextrow['text']]
                value=' / '.join(conditions)+(' · '+', '.join(durations) if durations else '')
                sensible=all(-100<=float(re.match(r'[−-]?\d+(?:\.\d+)?',c.replace('−','-'))[0])<=100 for c in conditions)
                if sensible:
                    result.append(_fact('stability','storage',scope+' · '+(' / '.join(types) or _t(lang,'시험조건 언급','Study condition mention')),value,section,row,entity=entity,state=_state(text),fields={'record_role':'condition_mention','identified_fields':['storage']+(['duration'] if durations else [])}))
            elif durations and (stable_line or _DURATION.fullmatch(text)):
                key='shelf_life' if re.search(r'shelf[ -]?life|사용기간|유효기간',text,re.I) else 'retest' if re.search(r'retest|재시험',text,re.I) else 'duration'
                result.append(_fact('stability',key,scope+' · '+_t(lang,'기재 기간','Reported duration'),', '.join(durations),section,row,entity=entity,state='document_stated' if key in {'shelf_life','retest'} else _state(text),fields={'record_role':'duration_mention'}))
        # Concrete formulation/process terms are compact concepts, not copied
        # source sentences. Generic mentions alone do not produce a fact.
        if re.search(r'manufactur|제조|공정|formulat|제형',title+' '+text,re.I):
            operations=[(_t(lang,ko,en),re.search(p,text,re.I)) for ko,en,p in [('칭량','Weighing',r'\bweigh(?:ing)?\b|칭량'),('체과','Sieving',r'\bsiev(?:e|ing)\b|체과'),('혼합','Blending',r'\bblend(?:ing)?\b|혼합'),('과립','Granulation',r'\bgranulat\w*|과립'),('건조','Drying',r'\bdry(?:ing)?\b|건조'),('정립','Milling',r'\bmill(?:ing)?\b|정립'),('타정','Compression',r'\bcompress(?:ion|ing)?\b|타정'),('코팅','Coating',r'\bcoat(?:ing|ed)?\b|코팅'),('이층정','Bilayer tablet',r'\bbi[ -]?layer\b|이층정|이중정'),('캡슐충전','Capsule filling',r'capsule fill|캡슐\s*충전') ]]
            steps=[label for label,match in sorted((x for x in operations if x[1]),key=lambda x:x[1].start())]
            if steps:result.append(_fact('other','manufacturing_process',_t(lang,'공정·제형 기재','Stated process/form'), ' · '.join(steps),section,row,entity=entity,state=_state(text),fields={'order_basis':'source_concepts_not_process_sequence'}))
            masses=re.findall(rf'{_NUM}\s*kg\b',text,re.I)
            if masses and re.search(r'batch|scale|제조단위|규모|배치',text+' '+title,re.I):result.append(_fact('other','batch_size',_t(lang,'제조 규모 기재','Stated manufacturing scale'),' · '.join(masses),section,row,entity=entity,state=_state(text)))
        # Physical properties retain quantitative relationships (including pH)
        # rather than displaying an isolated number or a copied paragraph.
        if re.search(r'solubility|soluble|용해도',text,re.I):
            joined=text;contexts=[]
            namespace=lambda r:tuple(r['source_ref'].get(k) for k in ('format','page','table','sheet','paragraph'))
            for following in rows[i+1:i+3]:
                if namespace(following)!=namespace(row):break
                joined+=' '+following['text'];contexts.append({'location':following['location'],'source_ref':deepcopy(following['source_ref']),'role':'wrapped_property_continuation'})
            expression=re.compile(rf'{_NUM}\s*(?:mg|[µμu]g|g)\s*/\s*mL(?:\s*(?:at\s*)?\(?\s*(?:pH\s*{_NUM}|{_NUM}\s*(?:°\s*C|℃))\s*\)?)?',re.I)
            pairs=[]
            for match in expression.finditer(joined):
                if re.match(r'\s+at\b',joined[match.end():],re.I):continue
                atom=match.group().strip()
                while atom.endswith(')') and atom.count(')')>atom.count('('):atom=atom[:-1].rstrip()
                pairs.append(atom)
            if pairs:
                result.append(_fact('product','solubility',_t(lang,'용해도 기재','Stated solubility'),' · '.join(dict.fromkeys(pairs)),section,{**row,'context_refs':contexts},entity=entity,state=_state(text)))
        for pname,ko,en,expr in [('pka','pKa 기재','Stated pKa',rf'\bpKa\b\s*(?:values?\s*)?(?:of|is|are|[:=])?\s*({_NUM}(?:\s*(?:and|[,/])\s*{_NUM})*)'),('molecular_weight','분자량','Molecular weight',rf'molecular weight\s*(?:of|is|[:=])?\s*({_NUM})')]:
            match=re.search(expr,text,re.I)
            if match:result.append(_fact('product',pname,_t(lang,ko,en),match[1],section,row,entity=entity,state=_state(text)))
        if re.search(r'container|packag|용기|포장',text+' '+title,re.I):
            packs=[_t(lang,ko,en) for ko,en,p in [('알루미늄 블리스터','Aluminium blister',r'alumini?um.{0,30}blister|알루미늄.{0,15}블리스터'),('HDPE 용기','HDPE container',r'\bHDPE\b'),('PTP 포장','PTP pack',r'\bPTP\b'),('유리 용기','Glass container',r'glass (?:bottle|vial|container)|유리\s*(?:병|바이알|용기)')] if re.search(p,text,re.I)]
            if packs:result.append(_fact('other','packaging',_t(lang,'포장 기재','Stated packaging'),' · '.join(packs),section,row,entity=entity,state=_state(text)))
        safety_heading=bool(re.search(r'warning|contraindicat|precaution|adverse|주의|경고|금기|이상반응|부작용',title,re.I))
        if safety_heading:
            concepts=[_t(lang,ko,en) for ko,en,p in [('임신','Pregnancy',r'pregnan|임신|임부'),('수유','Breastfeeding',r'breast.?feed|lactation|수유'),('간기능','Hepatic function',r'hepat|liver|간기능|간장애'),('신기능','Renal function',r'renal|kidney|신기능|신장애'),('어지러움','Dizziness',r'dizz|어지러'),('말초부종','Peripheral oedema',r'peripheral [oe]+dema|말초부종'),('저혈압','Hypotension',r'hypotension|저혈압'),('과민반응','Hypersensitivity',r'hypersensitiv|과민반응')] if re.search(p,text,re.I)]
            if concepts:
                kind=_t(lang,'금기 관련 항목','Contraindication-related concepts') if re.search(r'contraindicat|금기',title,re.I) else _t(lang,'주의·이상반응 관련 항목','Precaution / adverse-event concepts')
                result.append(_fact('safety','safety_statement',kind,' · '.join(concepts),section,row,entity='unassigned',state=_state(text),fields={'record_role':'source_topic_concept_not_patient_risk_or_contraindication_decision'}))
    return [x for x in result if x]


def _typed_facts(report,metrics,intelligence,lang):
    sections={s.get('id'):s for s in report.get('sections',[])}
    quality=intelligence.get('quality',{});facts=[]
    def add(cat,kind,label,value,item,**kwargs):
        facts.append(_fact(cat,kind,label,value,sections.get(item.get('section_id'),{}),item,**kwargs))
    for key,items in quality.get('identity',{}).items():
        for item in items:
            if key in {'product','ingredient','dosage_form','strength','manufacturer','route'}:
                add('product','product_name' if key=='product' else key,_t(lang,{'product':'제품명','ingredient':'주성분 기재','dosage_form':'제형','strength':'표시 함량','manufacturer':'제조원','route':'투여경로'}[key],key.replace('_',' ').title()),item.get('value'),item)
    for item in quality.get('composition',[]):
        parts=[_short(item.get(k)) for k in ('component','amount','function','strength')]
        add('product','composition',_t(lang,'조성','Composition'),' · '.join(p for p in parts if p),item,
            fields={'record_role':item.get('composition_context','stated_composition'),'component':item.get('component',''),'amount':item.get('amount',''),'function':item.get('function',''),'strength':item.get('strength','')})
    for item in quality.get('controls',[]):
        if item.get('record_kind')=='timepoint_observation':continue
        test=_short(item.get('test'),100)
        if not test:continue
        if item.get('criterion'):add('quality','criterion',test+' · '+_t(lang,'기준','criterion'),item['criterion'],item)
        if item.get('method'):add('quality','method',test+' · '+_t(lang,'방법','method'),item['method'],item)
        if not item.get('criterion') and not item.get('method'):add('quality','test_mention',_t(lang,'시험항목 언급','Test mention'),test,item)
        if item.get('result') not in (None,''):
            context=' · '.join(_short(item.get(k),80) for k in ('batch','sample','test') if _short(item.get(k),80))
            add('quality','reported_result',context or test,item['result'],item,state='reported_result',fields={'comparison':item.get('comparison','unassessed'),'unit':item.get('unit',''),'basis':item.get('basis',''),'test':test,'criterion':item.get('criterion','')})
            f=facts[-1]
            if f and item.get('criterion'):
                combined=f['display_value']+' · '+_t(lang,'기준 ','criterion ')+re.sub(r'\s+',' ',str(item['criterion'])).strip()
                if len(combined)<=MAX_DISPLAY:f['display_value']=combined;f['text']=f['label']+' · '+combined
    for item in metrics:
        s=sections.get(item.get('section_id'),{})
        stability=item.get('record_kind')=='timepoint_observation' or (item.get('timepoint') and re.match(r'^3\.2\.(?:S\.7|P\.8)(?:\.|$)',s.get('code','')))
        if item.get('result') in (None,''):continue
        parts=[_short(item.get(k),70) for k in ('batch','timepoint','test')]
        add('stability' if stability else 'quality','stability_result' if stability else 'reported_result',' · '.join(p for p in parts if p) or _t(lang,'시험 기재값','Reported test value'),item['result'],item,state='reported_result',fields={'comparison':item.get('comparison','unassessed'),'unit':item.get('unit',''),'basis':item.get('basis',''),'record_role':item.get('record_kind','reported_result')})
    for study in intelligence.get('nonclinical',{}).get('studies',[]):
        for key,ko,en in [('study_id','시험번호','Study ID'),('study_type','시험 종류','Study type'),('species','동물종','Species'),('route','투여경로','Route'),('duration','기간','Duration'),('doses','용량','Doses'),('noael','NOAEL 기재','Stated NOAEL'),('loael','LOAEL 기재','Stated LOAEL'),('findings','독성 소견','Findings'),('reversibility','회복·가역성','Recovery / reversibility')]:
            value=study.get(key)
            for part in value if isinstance(value,list) else [value]:
                if not part:continue
                field_label={'study_id':'study id','study_type':'study type','doses':'dose'}.get(key,key)
                origins=[f for f in study.get('facts',[]) if str(f.get('label','')).casefold()==field_label and re.sub(r'\s+',' ',str(f.get('value',''))).strip()==re.sub(r'\s+',' ',str(part)).strip()]
                if not origins:
                    origins=[{'location':study.get('location','')+' · '+_t(lang,'항목별 원문 위치 미확인','field-level source unresolved'), 'source_ref':{'scope':'study_section_only'},'verification_required':True}]
                for origin in origins:
                    item={**study,**{k:deepcopy(origin[k]) for k in ('location','source_ref','verification_required') if k in origin}}
                    add('nonclinical','study' if key in {'study_id','study_type'} else key,_t(lang,ko,en),part,item,state=_state(str(part),study.get('status','')),fields={'study_id':study.get('study_id',''),'study_type':study.get('study_type',''),'provenance_status':'field_source' if origin.get('source_ref',{}).get('scope')!='study_section_only' else 'study_section_only'})
    from ctd_dissolution_evidence import reported_similarity_factors
    for item in reported_similarity_factors(report.get('sections',[])):
        add('equivalence','equivalence_result',_t(lang,'문서 기재 f2','Document-reported f2'),item.get('raw_value'),item,state='source_statement',fields={'record_role':'reported_similarity_factor_not_in_vivo_BE'})
    for issue in intelligence.get('resolution',{}).get('issues',[]):
        for key,ko,en in [('title','검토 이슈','Review issue'),('question','확인 질문','Review question'),('action','대응 조치','Response action'),('response','기재 대응','Stated response')]:
            if issue.get(key):add('other','resolution',_t(lang,ko,en),issue[key],issue)
    return [f for f in facts if f]


def _clinical_facts(report,intelligence,lang,clinical_documents=None):
    from clinical_document import build_clinical_documents
    facts=[];sections={s.get('id'):s for s in report.get('sections',[])}
    bundle=clinical_documents if clinical_documents is not None else build_clinical_documents(report,intelligence)
    for doc in bundle.get('documents',[]):
        planids={f.get('id') for field in doc.get('study_plan',{}).get('fields',[]) for f in field.get('facts',[])}
        entries=[('development',f) for field in doc.get('study_plan',{}).get('fields',[]) for f in field.get('facts',[])]
        entries += [(topic.get('key'),f) for topic in doc.get('topics',[]) for f in topic.get('facts',[])]
        seen=set()
        for topic,item in entries:
            key=item.get('key','')
            token=(item.get('document_id'),item.get('section_id'),item.get('location'),key,str(item.get('value')),item.get('label_ko') if key=='table_field' else '')
            if token in seen:continue
            seen.add(token)
            section=sections.get(item.get('section_id'),{})
            if re.search(r'약자|약어|용어의?\s*정의|abbreviations?|glossary',str(section.get('title','')),re.I):continue
            safety_clause=key=='source_summary' and topic=='safety' and _SAFETY_CONTENT.search(str(item.get('value','')))
            if key in {'source_summary','table_statement'} and not safety_clause:continue
            if key in {'noael','loael'} and not re.search(r'\d|미확정|미기재|not\s+(?:determined|established)|^[-–—]$|^N/?A$',str(item.get('value','')),re.I):continue
            cat={'overview':'product','quality':'quality','toxicology':'nonclinical','safety':'safety','handling':'stability'}.get(topic,'other')
            if key in {'version','document_id','sponsor','product_code'}:cat='product'
            if key in {'noael','loael','species','study_id'}:cat='nonclinical' if topic=='toxicology' else 'other'
            isplan=item.get('id') in planids or topic=='development'
            if isplan:cat='safety' if key in {'safety_monitoring','stopping_rules'} else 'other'
            value=item.get('value')
            label=item.get('label_ko' if lang=='ko' else 'label_en') or key
            kind='safety_monitoring' if key in {'safety_monitoring','stopping_rules'} else 'study_plan' if isplan else 'product_name' if key=='product' else key
            extra={'clinical_topic':topic,'attribution':item.get('attribution','source_context_only')}
            if safety_clause:
                kind='safety_statement'
                labels=[(r'중단|중지|discontinu|stopping','중단·조치 기재','Stated stopping / action'),
                        (r'투여하지|복용하지|사용하지|초과.{0,25}(?:투여|사용)|금기|contraindicat|must not|should not|do not','투여 제한·금기 기재','Stated use restriction / contraindication'),
                        (r'모니터|관찰|검사|monitor','관찰·검사 기재','Stated monitoring / testing'),
                        (r'이상반응|부작용|adverse (?:events?|reactions?)','이상반응 기재','Stated adverse event')]
                selection=next(((pattern,_t(lang,ko,en)) for pattern,ko,en in labels if re.search(pattern,str(value),re.I)),(_SAFETY_CONTENT.pattern,_t(lang,'주의사항 기재','Stated precaution')))
                label=selection[1]
                extra.update(summary_mode='specific_safety_clause',heading_context=item.get('heading',section.get('title','')))
                animal=bool(re.search(r'\b(?:rats?|mice|dogs?|rabbits?|monkeys?)\b|랫드|마우스|비임상|동물실험',str(value),re.I))
                human=bool(re.search(r'\b(?:patients?|humans?|women)\b|환자|임부|사람',str(value),re.I))
                if animal and not human:cat='nonclinical';extra['population_context']='nonclinical_as_stated'
            fact=_fact(cat,kind,label,value,sections.get(item.get('section_id'),{}),item,state='planned' if isplan else _state(str(value),item.get('state','')),fields={'clinical_topic':topic,'attribution':item.get('attribution','source_context_only')})
            if fact and safety_clause:
                fact.update(extra)
                # A whole complete safety clause is permitted; arbitrary long
                # paragraph clipping remains excluded from default display.
                sentences=re.split(r'(?<=[.!?。])\s+(?=[A-Z가-힣])',str(value))
                complete=next((s.strip() for s in sentences if len(s.strip())<=MAX_DISPLAY and re.search(selection[0],s,re.I)),None)
                if complete:fact['display_value']=complete;fact['text']=label+' · '+complete
            if fact:facts.append(fact)
    return facts


def build_summary_details(report, metrics, intelligence, lang='ko', *, document_data=None, clinical_documents=None):
    """Return source-ordered category facts and section reading summaries."""
    if lang not in {'ko','en'}:raise ValueError('Use ko/en language')
    sections=[s for s in report.get('sections',[])[:MAX_SECTIONS] if s.get('kind')!='toc' and s.get('evidence_status') not in {'toc_only','heading_only','cross_reference_only'}
              and not re.search(r'목\s*차|table of contents|list of (?:tables|figures)',str(s.get('title','')),re.I)]
    facts=_typed_facts(report,metrics,intelligence,lang)+_clinical_facts(report,intelligence,lang,clinical_documents)
    allowed={s.get('id') for s in sections}
    facts=[f for f in facts if f['section_id'] in allowed]
    for section in sections:facts.extend(_reading_facts(section,lang))
    # Preserve different documents, sources, analytes and scopes even when the
    # displayed number happens to match. Deduplicate one physical typed fact.
    unique=[];seen=set();order={s.get('id'):i for i,s in enumerate(sections)}
    for fact in facts:
        token=(fact['document_id'],fact['section_id'],fact['location'],fact['category'],fact['kind'],fact['label'],fact['value'],fact['entity'],fact['statement_state'])
        if token not in seen:seen.add(token);unique.append(fact)
    unique.sort(key=lambda f:(order.get(f['section_id'],len(order)),0 if f['statement_state']=='reported_result' else 1))
    all_unique=unique
    omitted_count=max(0,len(unique)-MAX_DETAILS)
    limited=bool(omitted_count or len(report.get('sections',[]))>MAX_SECTIONS or report.get('limited') or any(f.get('value_omitted') for f in unique))
    unique=unique[:MAX_DETAILS]
    categories={}
    for category,expected in _EXPECTED.items():
        details=[f for f in unique if f['category']==category]
        identified={f['kind'] for f in details}
        identified.update(k for f in details for k in f.get('identified_fields',[]))
        if any(f['kind'] in {'method_id','column','mobile_phase','detection','flow_rate'} for f in details):identified.add('method')
        if any(f['kind'] in {'duration','storage'} and 'month' in f['value'].lower() for f in details):identified.add('duration')
        missing=[{'key':key,'label':_t(lang,ko,en),'status':'not_identified_in_read_scope','scope_note':_t(lang,'읽은 문서의 자동 요약에서 미식별 · 제출 누락 판정 아님','Not identified by this reading projection; not a missing submission decision')} for key,ko,en in expected if key not in identified]
        def priority(f):
            score={'reported_result':80,'stability_result':100,'criterion':75,'noael':100,'doses':85,'duration':75,'storage':75,'shelf_life':80,'study_plan':80,'composition':75,'ingredient':80,'product_name':90,'manufacturing_process':75,'packaging':70}.get(f['kind'],40)
            if category=='quality':
                if re.search(r'assay|함량|정량|potency',f['label'],re.I):score+=45
                elif re.search(r'impuri|related|불순물|유연',f['label'],re.I):score+=35
                elif re.search(r'dissol|용출',f['label'],re.I):score+=30
                elif re.search(r'description|colour|color|shape|성상|모양|색상',f['label'],re.I):score-=30
            return -score
        ranked=sorted(details,key=priority)
        visible=set();distinct=[]
        for fact in ranked:
            token=(fact['document_id'],fact['entity'],fact['kind'],fact['display_value'])
            if token not in visible:distinct.append(fact);visible.add(token)
        ranked=distinct
        if category=='quality':
            def test_group(f):
                text=f.get('test') or f['label']
                for group,pattern in [('assay',r'assay|함량|정량|potency'),('impurity',r'impuri|related|불순물|유연|degrad|MPA'),('dissolution',r'dissol|용출'),('uniformity',r'uniform|균일'),('water',r'water|moisture|수분|건조감량'),('microbiology',r'microb|미생물')]:
                    if re.search(pattern,text,re.I):return group
                return 'other'
            # A list of merged result cells remains visible in details, but is
            # not selected as though it were one clear individual result.
            ranked=[f for f in ranked if not (f['kind']=='reported_result' and re.fullmatch(r'\s*\d+(?:\.\d+)?%?(?:\s+\d+(?:\.\d+)?%?){1,}\s*',f['value']))]
            selected=[];groups=set()
            for f in ranked:
                group=(f['document_id'],f['entity'],test_group(f))
                if group not in groups:selected.append(f);groups.add(group)
                if len(selected)>=6:break
            for f in ranked:
                if f in selected:continue
                if f['kind']=='reported_result' and any(x['kind']=='reported_result' and (x['document_id'],x['entity'],test_group(x))==(f['document_id'],f['entity'],test_group(f)) for x in selected):continue
                if f['kind']=='criterion' and any(re.sub(r'\s+',' ',str(x.get('criterion',''))).strip()==f['value'] and (x['document_id'],x['entity'],test_group(x))==(f['document_id'],f['entity'],test_group(f)) for x in selected):continue
                if (f['document_id'],f['entity'],f['kind'],test_group(f)) in {(x['document_id'],x['entity'],x['kind'],test_group(x)) for x in selected}:continue
                selected.append(f)
                if len(selected)>=6:break
            ranked=selected
        # Prioritise important results/criteria, then source/scope diversity.
        highlights=[];scopes=set()
        for fact in ranked:
            scope=(fact['document_id'],fact['entity'])
            if scope not in scopes:highlights.append(fact);scopes.add(scope)
            if len(highlights)>=6:break
        scopes={(f['document_id'],f['entity'],f['kind']) for f in highlights}
        for fact in ranked:
            scope=(fact['document_id'],fact['entity'],fact['kind'])
            if scope not in scopes and fact not in highlights:highlights.append(fact);scopes.add(scope)
            if len(highlights)>=6:break
        if len(highlights)<6:highlights += [f for f in ranked if f not in highlights][:6-len(highlights)]
        categories[category]={'highlights':deepcopy(highlights),'details':details,'missing_fields':missing,
                              'coverage':{'fact_count':len(details),'available_fact_count':sum(f['category']==category for f in all_unique),'omitted_fact_count':sum(f['category']==category for f in all_unique)-len(details),'section_count':len({f['section_id'] for f in details}), 'document_count':len({f['document_id'] for f in details}), 'limited':limited,'basis':'read_scope_not_submission_completeness'}}
    summaries=[]
    for section in sections:
        selected=[f for f in unique if f['section_id']==section.get('id') and f['document_id']==section.get('document_id','')]
        categories_here=list(dict.fromkeys(f['category'] for f in selected))
        summaries.append({'section_id':section.get('id',''),**_source(section),'title':section.get('title',''),
                          'category_keys':categories_here,'facts':selected,'identified_fields':list(dict.fromkeys(f['kind'] for f in selected)),
                          'unidentified_fields':[], 'limited':bool(section.get('limited') or limited),
                          'status':'concrete_facts_identified' if selected else 'substantive_facts_not_identified'})
    return {'build':BUILD,'categories':categories,'section_summaries':summaries,'fact_count':len(unique),'available_fact_count':len(all_unique),'omitted_fact_count':omitted_count,
            'limited':limited,'review_status':'source_review_only','scope_note':_t(lang,'원문에 기재된 사실·계획·조건을 구분한 읽기 요약입니다. 승인·출하·안전성 결론을 만들지 않습니다.','Reading facts retain reported results, plans and conditions separately; no approval, release or safety conclusion is issued.')}
