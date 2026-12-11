"""Source-complete navigation of document tables, prose and figure OCR.

Topic labels organise evidence; they do not promote development data, typical
material properties or literature statements to approved product specifications.
"""
from copy import deepcopy
from hashlib import sha256
import json
import re

TOPICS = {
    'api':('원료·기원·약리','API, origin and pharmacology'),
    'excipients':('부형제·원료 특성','Excipients and material properties'),
    'formula':('처방·Formula sheet','Formulations and formula sheets'),
    'manufacturing':('제조방법·공정조건','Manufacturing and process conditions'),
    'physical':('물성·공정관리','Physical properties and in-process controls'),
    'quality':('품질시험·시험기준','Quality tests and criteria'),
    'dissolution':('비교용출·동등성','Dissolution and comparability'),
    'packaging':('포장·기타','Packaging and other content'),
}
_RULES = {
    'api':r'\bactive ingredients?|drug substance|\bAPI\b|pharmacolog|IMPDH|lymphocyt|semi[- ]synthetic|\bpKa\b|partition coefficient|\b(?:fungus|bacterium)\b|주성분|기원|원료의약품',
    'excipients':r'excipients?|typical properties|gelatinization|glass transition|moisture absorption|disintegrants?|povidon|starch|magnesium stearate|부형제|첨가제',
    'formula':r'formul(?:a|ation)|content ratio|amount\s*\(?\s*(?:mg|kg)|weigh|dispensing|원약분량|처방|투입량|칭량',
    'manufacturing':r'manufactur|\bstep\s*\d|kneading|mixing|drying|granulat|coating|compression|roller|filling depth|pan speed|inlet temp|outlet temp|equipment|제조|혼합|과립|타정|공정|건조',
    'physical':r'hardness|friability|thickness|disintegration|weight variation|mean weight|individual weight|in[- ]process|\bIPC\b|loss on drying|\bLOD\b|leak test|물성|경도|마손|붕해|공정관리',
    'quality':r'test items|specifications?|acceptance criteri|identification|\bassay\b|individual impurity|total impurit|품질|기준|규격|확인시험|함량|유연물질',
    'dissolution':r'dissolution|\bf\s*\(\s*2\s*\)|similarity factor|comparative|bioequivalence|용출|동등성',
    'packaging':r'container|packag|blister|\bPVC\b|polyvinyl chloride|alumini?um|microbiolog|compatibility|overages|포장|용기|미생물|배합적합',
}
_ORIGIN = re.compile(r'(?P<entity>[A-Z][a-z][a-z-]*(?:[ -][a-z][a-z-]*){0,4})\s*\((?P<abbr>[A-Z][A-Z0-9-]{1,9})\)\s*(?i:,\s*a product of\s+(?:a\s+|an\s+|the\s+)?)(?P<origin>[A-Z][A-Za-z -]{1,55}?(?i:fungus|bacterium|plant))')
_DERIVATIVE = re.compile(r'(?P<entity>[A-Z][A-Za-z-]*(?:\s+[A-Za-z-]+){0,4})\s*\((?P<abbr>[A-Z][A-Z0-9-]{1,9})\)\s+(?i:is the semi-synthetic)\s+(?P<link>[^.]{1,100}?)\s+(?i:of)\s+(?P<parent>[A-Z][A-Z0-9-]{1,9})\s*\.')


def _digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()[:24]


def _source(record,unit):
    return {'document_id':record.get('file_id',''),'document_name':record.get('name',''),
            'location':unit.get('location',''),'source_ref':deepcopy(unit.get('source_ref',{}))}


def _header(text):
    return bool(re.search(r'Confidential',text,re.I) and re.search(r'Page\s*[:：]?\s*\d+\s*/\s*\d+',text,re.I))


def _footer(text):
    return bool(re.fullmatch(r'\s*CTD[- ]Module\s*3\s*[–—-]\s*Body of Data\s*/\s*Drug Product\s*',text,re.I))


def _contents(text):
    lines=[line.strip() for line in text.splitlines() if line.strip()]
    if lines and re.fullmatch(r'(?:table of )?contents|목\s*차',lines[0],re.I):
        return True
    return sum(bool(re.search(r'\.{3,}\s*\d+\s*$',line)) for line in lines)>=3


def _topics(text,caption=''):
    combined=caption+'\n'+text
    return [key for key,pattern in _RULES.items() if re.search(pattern,combined,re.I)] or ['packaging']


def _title(text,caption,kind):
    if caption:
        lines=[line.strip() for line in caption.splitlines() if line.strip()]
        indices=[i for i,line in enumerate(lines) if re.match(r'(?:Table|Figure|Comparison|Step\.?\s*\d)',line,re.I)]
        if indices:
            return ' '.join(lines[indices[-1]:])[:240]
    first=next((line.strip().replace('\t',' · ') for line in text.splitlines() if line.strip()),'')
    return first[:240] or kind


def _table_topics(entry,text):
    cells=[unit.get('text','').split('\t') for unit in entry['units']]
    if re.search(r'component\s+grade\s+function\s+manufacturer',re.sub(r'\s+',' ',text),re.I):
        return ['excipients']
    if re.search(r'typical properties|glass transition|gelatinization',text+' '+entry['caption'],re.I) and re.search(r'viscosity|gelatinization|glass transition|particle size',text,re.I):
        return ['excipients']
    roles=r'^(?:drug substance|active ingredient|API|binder|disintegrant|lubricant|coating agent)$'
    if sum(len(row)==4 and bool(re.fullmatch(roles,row[-1].strip(),re.I)) and bool(re.fullmatch(r'\d+(?:\.\d+)?',row[1].strip())) for row in cells)>=2:
        return ['formula','api','excipients']
    if re.search(r'time\s*\(\s*min|average dissolution rate',text,re.I):
        return ['dissolution']
    if re.search(r'\bformula\b',text,re.I):
        return ['formula']
    return _topics(text) if any(re.search(pattern,text,re.I) for pattern in _RULES.values()) else _topics(text,entry['caption'])


def build_document_inventory(records, *, composition=None):
    items=[];origins=[];documents=[];raw_count=0;seen_origins=set()
    for record in records:
        result=record.get('result',{})
        units=result.get('units',[])
        raw_count+=len(units)
        documents.append({'id':record.get('file_id',''),'name':record.get('name',''),
                          'pages':result.get('pdf_pages'), 'processed_pages':result.get('processed_pages',[]),
                          'truncated':bool(result.get('truncated')),
                          'unreadable_pages':result.get('unreadable_pages',[]),
                          'figure_ocr':{key:deepcopy(value) for key,value in result.items() if key.startswith('figure_')},
                          'source_units':len(units)})
        tables={};context={};document_items=[]
        for index,unit in enumerate(units):
            text=str(unit.get('text',''));ref=unit.get('source_ref',{})
            page=ref.get('page',ref.get('sheet',''))
            source=_source(record,unit)
            flat=re.sub(r'\s+',' ',text).strip()
            for expression,kind in ((_ORIGIN,'origin'),(_DERIVATIVE,'semisynthetic_relationship')):
                for match in expression.finditer(flat):
                    token=(record.get('file_id'),kind,match.group(0))
                    if token in seen_origins:
                        continue
                    seen_origins.add(token)
                    origins.append({'kind':kind,**match.groupdict(),**source,
                                    'source_text':match.group(0),'verification_required':bool(ref.get('ocr'))})
            namespace=(ref.get('format'),ref.get('part'),ref.get('sheet'),ref.get('page'),ref.get('table'))
            is_table=ref.get('table') is not None and ref.get('row') is not None
            figure=ref.get('figure') is not None or ref.get('text_mode') in {'figure_ocr','embedded_figure_ocr','ocr_figure'}
            if is_table:
                if namespace not in tables:
                    entry={'id':'ddi_'+_digest([record.get('file_id'),namespace]),'kind':'table',
                           **source,'units':[],'caption':context.get(page,''),'page':page}
                    tables[namespace]=entry;document_items.append(entry)
                tables[namespace]['units'].append(deepcopy(unit))
            else:
                kind='figure' if figure else 'narrative'
                entry={'id':'ddi_'+_digest([record.get('file_id'),index,ref,text]),'kind':kind,**source,
                       'units':[deepcopy(unit)],'caption':context.get(page,''),'page':page}
                document_items.append(entry)
                if not figure and not _footer(text):
                    context[page]=text[-1000:]
        for entry in document_items:
            text='\n'.join(unit.get('text','') for unit in entry['units'])
            entry['text']=text
            entry['kind']='running_header' if _header(text) else 'running_footer' if _footer(text) else 'contents' if _contents(text) else entry['kind']
            entry['topics']=_table_topics(entry,text) if entry['kind']=='table' else _topics(text,entry['caption'])
            entry['title']=_title(text,entry['caption'],entry['kind'])
            entry['source_rows']=len(entry['units'])
            entry['ocr_unverified']=any(unit.get('source_ref',{}).get('ocr') for unit in entry['units'])
            if entry['kind']=='table':
                entry['rows']=[{'cells':unit.get('text','').split('\t'),
                                'source_cells':deepcopy(unit.get('source_cells',[])),
                                **_source(record,unit)} for unit in entry['units']]
            items.append(entry)
    visible=[item for item in items if item['kind'] not in {'running_header','running_footer','contents'}]
    inventory = {'documents':documents,'origin_relationships':origins,'items':visible,
            'running_metadata':[item for item in items if item['kind'] in {'running_header','running_footer','contents'}],
            'coverage':{'source_units':raw_count,'accounted_units':sum(len(item['units']) for item in items),
                        'data_blocks':len(visible),'tables':sum(item['kind']=='table' for item in visible),
                        'figure_blocks':sum(item['kind']=='figure' for item in visible)}}
    from pdf_semantic_data import build_pdf_semantic_data
    inventory['structured_data'] = build_pdf_semantic_data(inventory, composition=composition)
    return inventory
