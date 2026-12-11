"""Conservative PDF material facts from explicit cells and descriptive prose.

No I/O, product-name defaults or regulatory comparisons. Inventory origin links
are reused unchanged. Typical material properties remain general references;
excipient suppliers never become drug-product manufacturing sites.
"""
from copy import deepcopy
from hashlib import sha256
import json
import math
import re

_NUMBER = r'(?:\d+(?:\.\d+)?|\.\d+)'
_N = re.compile(r'^'+_NUMBER+r'$')
_CRITERIA = re.compile(r'^(?:criteria|properties|property|characteristics?)$',re.I)
_TYPICAL = re.compile(r'\bTypical\s+Properties\s+of\s+([^\n]{1,100})',re.I)
_PROPERTY = re.compile(r'^(?:glass transition|particle size|colou?r|moisture absorption|MW\b|ash content|rel\.?\s*viscosity|gelatinization|bulk density|tapped density|Carr|flow rate|moisture|water activity|typical use)',re.I)
_ACTIVE = re.compile(r'^(?:drug substance|active ingredient|active substance|API)$',re.I)
_FORM_ROLE = re.compile(r'^(?:drug substance|active ingredient|active substance|API|binder|disintegrant|lubricant|coating agent|filler|diluent|excipient)$',re.I)
_EXCIPIENT_ROLE = re.compile(r'^(?:binder|disintegrant|lubricant|coating agent|filler|diluent|excipient|glidant|solubilizer|solubiliser|buffer|solvent|vehicle|preservative|antioxidant|surfactant|colorant|colourant|plasticizer|plasticiser|stabilizer|stabiliser)$',re.I)
_APPEARANCE = re.compile(r'(?:^|\n)[ \t]*(?P<entity>[A-Z][A-Za-z ()-]{0,100}?)\s+is\s+a\s+(?P<value>[^.]{1,100}?(?:powder|crystals?))\s*\.',re.M)
_SOLUBILITY = re.compile(r'(?P<value>'+_NUMBER+r')\s*(?P<unit>(?:[µμu]g|mg|g)\s*/\s*(?:mL|L))\s+at\s+(?P<condition>pH\s*'+_NUMBER+r')',re.I)
_PARTITION = re.compile(r'(?:apparent\s+)?partition\s+coefficient\s+(?P<medium>[\s\S]{1,160}?)\s+is\s+(?P<value>'+_NUMBER+r')',re.I)
_PKA = re.compile(r'(?P<value>'+_NUMBER+r')\s+for\s+the\s+(?P<group>[A-Za-z-]+)\s+group',re.I)


def _flat(value):return re.sub(r'\s+',' ',str(value or '')).strip()

def _id(*values):return 'material_'+sha256(json.dumps(values,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()[:24]

def _cells(unit):
    """Return ordered physical cells; never reconstruct shifted/spanning fields."""
    if unit.get('truncated') or unit.get('complete') is False or unit.get('trailing_line_incomplete'):return []
    ref=unit.get('source_ref',{})
    explicit=unit.get('source_cells') or ref.get('source_cells')
    if explicit:
        result=[]
        for cell in explicit:
            if not isinstance(cell,dict):return []
            text=cell.get('raw_text',cell.get('text'));column=cell.get('column');span=cell.get('span',1);box=cell.get('bbox',cell.get('cell_bbox'))
            if (not isinstance(text,str) or type(column) is not int or column<1 or type(span) is not int or span<1
                    or cell.get('vertical_merge') not in (None,'') or not isinstance(box,(list,tuple)) or len(box)!=4):return []
            result.append({'text':text,'column':column,'span':span,'bbox':list(box),'raw_lines':True})
    else:
        values=str(unit.get('text','')).split('\t');grid=ref.get('grid_cells',[]);boxes=ref.get('cell_bboxes',[])
        raw=ref.get('raw_cell_texts');raw_ok=isinstance(raw,list) and len(raw)==len(values) and all(isinstance(x,str) for x in raw)
        if len(values)!=len(grid) or len(values)!=len(boxes):return []
        result=[]
        for i,(text,g,box) in enumerate(zip(values,grid,boxes)):
            col=g.get('column');span=g.get('span',1)
            if (type(col) is not int or col<1 or type(span) is not int or span<1 or g.get('vertical_merge') not in (None,'')
                    or not isinstance(box,(list,tuple)) or len(box)!=4):return []
            counts=ref.get('cell_line_counts',[])
            result.append({'text':raw[i] if raw_ok else text,'column':col,'span':span,'bbox':list(box),'raw_lines':raw_ok,
                           'line_count':counts[col-1] if len(counts)>=col else None})
    if not result or any(a['column']+a['span']!=b['column'] for a,b in zip(result,result[1:])):return []
    if any(not all(isinstance(x,(int,float)) and math.isfinite(x) for x in c['bbox']) or c['bbox'][0]>=c['bbox'][2] or c['bbox'][1]>=c['bbox'][3] for c in result):return []
    return result


def _same_grid(a,b):
    return len(a)==len(b) and all(x['column']==y['column'] and x['span']==y['span'] and abs(x['bbox'][0]-y['bbox'][0])<=1 and abs(x['bbox'][2]-y['bbox'][2])<=1 for x,y in zip(a,b))


def _cell_ref(unit,cell):
    ref=deepcopy(unit.get('source_ref',{}));ref.update(cell=cell['column'],column=cell['column'],span=cell['span'],cell_bbox=deepcopy(cell['bbox']),cell_raw_text=cell['text'])
    return ref


def _source_text(unit):
    cells=_cells(unit)
    return '\t'.join(cell['text'] for cell in cells) if cells else unit.get('text','')


def _fact(item,unit,attribute,value,entity,context,cell=None,*,unit_name='',conditions=None,evidence=None,layout_candidate=False,role='material'):
    ref=_cell_ref(unit,cell) if cell else deepcopy(unit.get('source_ref',{}))
    references=[ref]+[x.get('source_ref',{}) for x in (evidence or [])]
    ocr=any(r.get('ocr') or r.get('verification')=='ocr_unverified' or str(r.get('text_mode','')).startswith('ocr') for r in references)
    status='ocr_unverified' if ocr else 'layout_alignment_candidate' if layout_candidate else 'source_literal'
    return {'id':_id(item.get('document_id'),item.get('id'),ref,attribute,value),'entity':entity,'entity_role':role,
            'attribute':attribute,'value_raw':value,'unit':unit_name,'conditions_raw':deepcopy(conditions or []),'context':context,
            'document_id':item.get('document_id',''),'document_name':item.get('document_name',''),'location':unit.get('location',item.get('location','')),
            'source_ref':ref,'source_text':_source_text(unit),'evidence':deepcopy(evidence or []),
            'source_verification':status,'verification_required':ocr or layout_candidate,
            'verification':{'status':status,'required':ocr or layout_candidate},'comparison':'unassessed'}


def _evidence(item,unit):
    return {'document_id':item.get('document_id',''),'location':unit.get('location',item.get('location','')),
            'source_ref':deepcopy(unit.get('source_ref',{})),'text':_source_text(unit)}


def _header_signatures(inventory):
    signatures={}
    for item in inventory.get('running_metadata',[]):
        if item.get('kind')!='running_header':continue
        lines=[_flat(u.get('text','')) for u in item.get('units',[]) if re.search(r'\b3\.2\.[SP](?:\.|\b)',u.get('text',''),re.I)]
        if lines:signatures[(item.get('document_id'),item.get('page'))]=tuple(lines)
    return signatures


def _unit(attribute,value):
    if re.match(r'colou?r',_flat(attribute),re.I):return ''
    found=re.search(r'\((%|kDa|g/\s*cc|g/\s*sec|micron|[µμ]m)\)|\bin\s+(°\s*C|[µμ]m|%)',attribute,re.I)
    if found:return next(g for g in found.groups() if g is not None)
    return '%' if value.rstrip().endswith('%') else ''


def _property_values(attribute,value,cell):
    """Split only explicit aligned percentile rows or parenthesised RH entries."""
    percentiles=list(re.finditer(r'\bX\s*(\d{1,3})\s*%',attribute,re.I))
    if re.match(r'particle size',_flat(attribute),re.I) and percentiles:
        lines=[x.strip() for x in value.splitlines() if x.strip()]
        candidate=False
        if len(lines)!=len(percentiles) and cell.get('line_count')==len(percentiles):
            lines=value.split();candidate=True
        if len(lines)!=len(percentiles) or len({m[1] for m in percentiles})!=len(percentiles) or not all(_N.fullmatch(x) for x in lines):return []
        prefix=attribute[:percentiles[0].start()].strip()
        return [(prefix+' X'+m[1]+'%',v,[],candidate) for m,v in zip(percentiles,lines)]
    if re.match(r'moisture absorption',_flat(attribute),re.I):
        pairs=list(re.finditer(_NUMBER+r'\s*\([^)]{1,120}\)',value))
        if len(pairs)>=2 and not re.sub(_NUMBER+r'\s*\([^)]{1,120}\)','',value).strip():
            return [(attribute,m.group(),re.findall(r'\([^)]*\)',m.group()),False) for m in pairs]
    return [(attribute,value,re.findall(r'\([^)]*\)',attribute),False)]


def _properties(item,header,rows,continuation=None):
    output=[];evidence=[_evidence(header['item'],header['unit'])]
    if continuation:evidence+=continuation
    for unit,cells in rows:
        if len(cells)!=2 or any(c['span']!=1 for c in cells) or not _same_grid(header['cells'],cells):continue
        attribute,value=cells[0]['text'],cells[1]['text']
        if not attribute.strip() or not value.strip() or _CRITERIA.fullmatch(_flat(attribute)):continue
        for attr,val,conditions,candidate in _property_values(attribute,value,cells[1]):
            fact=_fact(item,unit,attr,val,header['entity'],'general_reference',cells[1],unit_name=_unit(attribute,val),conditions=conditions,evidence=evidence,layout_candidate=candidate)
            fact['attribute_raw']=attribute
            fact['attribute_source_ref']=_cell_ref(unit,cells[0]);fact['header_source_ref']=deepcopy(header['unit']['source_ref'])
            if continuation:fact['continuation_evidence']=deepcopy(continuation)
            output.append(fact)
    return output


def extract_material_data(inventory):
    """Extract declared materials without using any case-specific reference data."""
    output={'relationships':deepcopy(inventory.get('origin_relationships',[])),'excipients':[],'api_suppliers':[],'material_components':[],'properties':[],
            'api_physicochemical':[],'input_apis':[],'related_substance_roles':[],'facts':[],'limitations':[]}
    signatures=_header_signatures(inventory);items=inventory.get('items',[]);page_items={}
    for item in items:page_items.setdefault((item.get('document_id'),item.get('page')),[]).append(item)
    typical_headers={}
    for item in items:
        if item.get('kind')!='table':continue
        rows=[(u,_cells(u)) for u in item.get('units',[])];rows=[(u,c) for u,c in rows if c]
        if not rows:continue
        hu,hc=rows[0];labels=[_flat(c['text']).casefold() for c in hc]
        # Explicit four-column supplier table; column order can vary, merged headers cannot.
        if len(hc)==4 and all(c['span']==1 for c in hc) and set(labels)=={'component','grade','function','manufacturer'}:
            columns={name:labels.index(name) for name in labels}
            for unit,cells in rows[1:]:
                if len(cells)!=4 or any(c['span']!=1 for c in cells) or not _same_grid(hc,cells):continue
                entity=cells[columns['component']]['text']
                if not entity.strip():continue
                function=_flat(cells[columns['function']]['text'])
                role='input_api' if _ACTIVE.fullmatch(function) else 'excipient' if _EXCIPIENT_ROLE.fullmatch(function) else 'material_component_unassigned'
                supplier_role='input_api_supplier' if role=='input_api' else 'excipient_supplier' if role=='excipient' else 'material_supplier'
                record={'entity':entity,'entity_role':role,'supplier_role':supplier_role,'document_id':item.get('document_id',''),
                        'document_name':item.get('document_name',''),'location':unit.get('location',''),'source_ref':deepcopy(unit.get('source_ref',{})),'field_sources':{}}
                for key,attribute in [('grade','specification_grade'),('function','function'),('manufacturer','supplier')]:
                    cell=cells[columns[key]];fact=_fact(item,unit,attribute,cell['text'],entity,'product_component_declaration',cell,evidence=[_evidence(item,hu)],role=role)
                    fact['component_source_ref']=_cell_ref(unit,cells[columns['component']]);fact['supplier_role']=supplier_role if key=='manufacturer' else ''
                    record[attribute]=cell['text'];record['field_sources'][attribute]=deepcopy(fact['source_ref']);output['facts'].append(fact)
                output['excipients' if role=='excipient' else 'api_suppliers' if role=='input_api' else 'material_components'].append(record)
        # Two-column general-property tables require a literal typical-properties caption.
        typical=_TYPICAL.search(item.get('caption',''))
        is_header=len(hc)==2 and all(c['span']==1 for c in hc) and bool(_CRITERIA.fullmatch(_flat(hc[0]['text'])))
        header=None;continuation=None
        if is_header and typical:
            entity=hc[1]['text'] if _flat(hc[1]['text']).casefold() not in {'value','values'} else typical[1].strip()
            named_header=_flat(hc[1]['text']).casefold() not in {'value','values'}
            caption_entity=_flat(typical[1]).rstrip(' .:').casefold()
            if entity.strip() and (not named_header or _flat(entity).rstrip(' .:').casefold()==caption_entity):
                header={'item':item,'unit':hu,'cells':hc,'entity':entity}
                typical_headers[(item.get('document_id'),item.get('page'))]=header
                output['properties']+=_properties(item,header,rows[1:])
        elif len(hc)==2 and _PROPERTY.match(_flat(hc[0]['text'])):
            doc,page=item.get('document_id'),item.get('page');previous=typical_headers.get((doc,page-1)) if type(page) is int else None
            previous_items=page_items.get((doc,page-1),[]) if type(page) is int else []
            current_items=page_items.get((doc,page),[])
            if (previous and previous_items and previous_items[-1].get('id')==previous['item'].get('id') and current_items[0].get('id')==item.get('id')
                    and signatures.get((doc,page)) and signatures.get((doc,page))==signatures.get((doc,page-1)) and _same_grid(previous['cells'],hc)):
                continuation=[{'document_id':doc,'from_page':page-1,'to_page':page,'status':'same_version_header_and_cell_grid','source_ref':deepcopy(item.get('source_ref',{}))}]
                output['properties']+=_properties(item,previous,rows,continuation)
            else:output['limitations'].append('A headerless material-property table was retained without assigning a material across pages.')
        # Explicit formulation roles, with no amount-unit inference from a missing header.
        role_rows=[(u,c) for u,c in rows if len(c)==4 and all(x['span']==1 for x in c) and _FORM_ROLE.fullmatch(_flat(c[-1]['text']))]
        if len(role_rows)>=2:
            for unit,cells in role_rows:
                if _ACTIVE.fullmatch(_flat(cells[-1]['text'])):
                    fact=_fact(item,unit,'declared_formulation_role',cells[-1]['text'],cells[0]['text'],'formulation_declaration',cells[-1],role='input_api')
                    fact['amount_raw']=cells[1]['text'];fact['amount_unit']='';fact['component_source_ref']=_cell_ref(unit,cells[0]);fact['amount_source_ref']=_cell_ref(unit,cells[1])
                    output['input_apis'].append(fact)
        # A related substance appearing beneath an explicit Impurity label is not an input API.
        if re.search(r'test\s*items?[\s\S]*specifications?',item.get('text',''),re.I):
            for unit,cells in rows:
                if cells and re.match(r'^\s*Impurit',cells[0]['text'],re.I):
                    for relation in output['relationships']:
                        entity=relation.get('entity','')
                        if relation.get('document_id')==item.get('document_id') and entity and _flat(entity).casefold() in _flat(cells[0]['text']).casefold():
                            output['related_substance_roles'].append(_fact(item,unit,'declared_impurity_role',entity,entity,'development_quality_comparison',cells[0],role='related_substance_impurity'))
    for item in items:
        if item.get('kind')!='narrative':continue
        for unit in item.get('units',[]):
            text=unit.get('text','');appearance=_APPEARANCE.search(text)
            if not appearance or not re.search(r'solub|partition coefficient|pKa',text,re.I):continue
            entity=appearance['entity'].strip();records=[]
            records.append(('appearance',appearance['value'],'',[],appearance.span('value')))
            for match in _SOLUBILITY.finditer(text):records.append(('solubility',match['value'],match['unit'],[match['condition']],match.span('value')))
            for match in _PARTITION.finditer(text):records.append(('apparent_partition_coefficient',match['value'],'',[match['medium']],match.span('value')))
            pka=re.search(r'\bpKa\b',text,re.I)
            if pka:
                end=min(len(text),pka.start()+350)
                sentence_end=re.search(r'\.(?!\d)',text[pka.start():end])
                if sentence_end:end=pka.start()+sentence_end.end()
                for match in _PKA.finditer(text,pka.start(),end):
                    records.append(('pKa · '+match['group']+' group',match['value'],'',[],match.span('value')))
            for attribute,value,unit_name,conditions,span in records:
                fact=_fact(item,unit,attribute,value,entity,'general_reference',unit_name=unit_name,conditions=conditions,role='described_substance')
                fact['source_ref']['text_span']=list(span);fact['subject_as_stated']=appearance['entity'];output['api_physicochemical'].append(fact)
    output['facts']+=output['properties']+output['api_physicochemical']+output['input_apis']+output['related_substance_roles']
    output['limitations']=list(dict.fromkeys(output['limitations']))
    return output
