"""Conservative, lossless dissolution semantics from physical PDF table cells.

This parser never calculates f2 or decides equivalence. Native cell columns,
spans and explicit caption declarations supply relationships; missing values
remain source slots, not shifted observations or numeric zeroes.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
import re

_NUMBER = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)'
_TIME = re.compile(rf'^({_NUMBER})\s*(min(?:ute)?s?|minutes?|분)?$', re.I)
_F2 = re.compile(r'^f\s*(?:\(\s*2\s*\)|₂|2)$', re.I)
_MEDIUM = re.compile(r'^(?:p\s*h\s*([0-9]+(?:\.[0-9]+)?)|water|정제수|물)$', re.I)
_BATCH_ROLE = re.compile(r'\(\s*([A-Za-z0-9][\w./-]{1,39})\s*,\s*(Test(?:\s+drug)?|Reference|Ref\.?)\s*\)',re.I)


def _digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()[:24]


def _flat(value):
    return re.sub(r'\s+',' ',str(value or '')).strip()


def _medium(value):
    text=re.sub(r'\s+','',str(value or '')).replace('-','')
    match=_MEDIUM.fullmatch(text)
    return ('pH '+match[1] if match[1] else 'Water') if match else ''


def _ref(table,row,cell):
    ref=deepcopy(row.get('source_ref',{}))
    ref.update(cell=cell['cell'],column=cell['column'],span=cell['span'])
    if cell.get('bbox') is not None:
        ref.update(bbox=deepcopy(cell['bbox']),bbox_units=ref.get('bbox_units','pdf_points'))
    return ref


def _cells(row):
    """Return explicit cells in supplied order, preserving native newlines."""
    source=row.get('source_cells')
    reference=row.get('source_ref',{})
    if isinstance(source,list) and source:
        result=[];last=0
        for index,cell in enumerate(source,1):
            if not isinstance(cell,dict):return None
            column,span=cell.get('column'),cell.get('span',1)
            if type(column) is not int or type(span) is not int or column<=last or not 1<=span<=64:return None
            last=column+span-1
            raw=cell.get('text','')
            if raw is None:raw=''
            if not isinstance(raw,str):return None
            geometry=reference.get('grid_cells',[])
            matching=[g for g in geometry if isinstance(g,dict) and g.get('column')==column and g.get('span')==span]
            legacy_merge=matching[0].get('vertical_merge','') if len(matching)==1 else ''
            result.append({**deepcopy(cell),'cell':cell.get('cell',column),'column':column,'span':span,'text':raw,
                           'merge':cell.get('vertical_merge',cell.get('merge',legacy_merge))})
        return result
    geometry=reference.get('grid_cells')
    values=row.get('cells')
    if not isinstance(values,list):values=str(row.get('text','')).split('\t')
    if not isinstance(geometry,list) or len(geometry)!=len(values):return None
    boxes=reference.get('cell_bboxes',[])
    result=[];last=0
    for index,(raw,grid) in enumerate(zip(values,geometry),1):
        if not isinstance(grid,dict):return None
        column,span=grid.get('column'),grid.get('span')
        if type(column) is not int or type(span) is not int or column<=last or not 1<=span<=64:return None
        last=column+span-1
        result.append({'cell':column,'column':column,'span':span,'text':'' if raw is None else str(raw),
                       'merge':grid.get('vertical_merge',''),
                       'bbox':deepcopy(boxes[index-1]) if index<=len(boxes) else None})
    return result


def _tables(source,document_id,document_name):
    if isinstance(source,dict) and isinstance(source.get('items'),list):
        return [deepcopy(item) for item in source['items'] if item.get('kind')=='table']
    if isinstance(source,dict) and ('units' in source or 'rows' in source):return [deepcopy(source)]
    if isinstance(source,dict) and isinstance(source.get('result'),dict):
        document_id=source.get('file_id',document_id);document_name=source.get('name',document_name)
        source=source['result'].get('units',[])
    if not isinstance(source,list):raise TypeError('Expected inventory, table entries or native PDF units')
    if source and all(isinstance(item,dict) and item.get('kind')=='table' for item in source):return deepcopy(source)
    tables=[];positions={};context={}
    for unit in source:
        if not isinstance(unit,dict):continue
        ref=unit.get('source_ref',{});page=ref.get('page')
        if ref.get('format')!='pdf':continue
        if type(ref.get('table')) is not int or type(ref.get('row')) is not int:
            if not ref.get('ocr') and unit.get('text','').strip():context[page]=deepcopy(unit)
            continue
        key=(unit.get('document_id',document_id),ref.get('page'),ref.get('table'),ref.get('part'))
        if key not in positions:
            positions[key]=len(tables)
            caption=context.get(page,{})
            tables.append({'kind':'table','document_id':key[0],'document_name':unit.get('document_name',document_name),
                           'source_ref':deepcopy(ref),'units':[],'caption':caption.get('text',''),
                           'caption_source_ref':deepcopy(caption.get('source_ref',{}))})
        tables[positions[key]]['units'].append(deepcopy(unit))
    return tables


def _rows(table):
    rows=table.get('units') or table.get('rows') or []
    if not isinstance(rows,list):return []
    output=[];identity=None;seen=set()
    for row in rows:
        if not isinstance(row,dict):return []
        ref=row.get('source_ref',{})
        namespace=(ref.get('format'),ref.get('page'),ref.get('table'),ref.get('part'))
        if (namespace[0]!='pdf' or type(namespace[1]) is not int or type(namespace[2]) is not int
                or type(ref.get('row')) is not int or ref['row']<1):return []
        if identity is None:identity=namespace
        if namespace!=identity or ref['row'] in seen:return []
        seen.add(ref['row']);cells=_cells(row)
        if not cells or row.get('truncated') or row.get('complete') is False:return []
        output.append((row,cells))
    return sorted(output,key=lambda pair:pair[0]['source_ref']['row'])


def _unit_declaration(table,rows):
    # A coating amount such as "3%" in a caption is not a dissolution unit.
    for row,cells in rows:
        for cell in cells:
            text=_flat(cell['text'])
            if re.search(r'dissolution\s+rate\s*\(\s*%\s*\)',text,re.I):
                return '%',_ref(table,row,cell),cell['text']
    caption=table.get('caption','')
    match=re.search(r'dissolution\s+rate\s*\(\s*%\s*\)',caption,re.I)
    if match:return '%',deepcopy(table.get('caption_source_ref',{})),match[0]
    return '',None,''


def _caption_context(table):
    caption=str(table.get('caption',''))
    media={_medium(match[0]) for match in re.finditer(r'\bpH\s*\d+(?:\.\d+)?\b|\bwater\b',caption,re.I)}-{''}
    batches={}
    for match in _BATCH_ROLE.finditer(caption):
        role='Test' if match[2].lower().startswith('test') else 'Reference'
        batches.setdefault(role,[]).append((match[1],match[0]))
    mapping={role:values[0] for role,values in batches.items() if len(set(values))==1}
    if len({value[0] for value in mapping.values()})!=len(mapping):mapping={}
    return (next(iter(media)) if len(media)==1 else ''),mapping


def _table_entity(table):
    text=str(table.get('caption',''))
    substance=bool(re.search(r'\bdrug substance\b|\bAPI\b|원료의약품',text,re.I))
    product=bool(re.search(r'\btablets?\b|\bcapsules?\b|drug product|완제품|완제의약품',text,re.I))
    return 'drug_product' if product and not substance else 'drug_substance' if substance and not product else 'unassigned'


def _x_matches(left,right):
    a,b=left.get('bbox'),right.get('bbox')
    if a is None or b is None:return True
    if not isinstance(a,(list,tuple)) or not isinstance(b,(list,tuple)) or len(a)!=4 or len(b)!=4:return False
    return all(isinstance(v,(int,float)) and math.isfinite(v) for v in [*a,*b]) and abs(a[0]-b[0])<=1 and abs(a[2]-b[2])<=1


def _quality_leaves(table,rows):
    """Split a quality cell only when its original line boxes prove alignment."""
    headings={'test':[],'criterion':[],'result':[]}
    aliases={'test':{'test','testitem','testitems','parameter','시험항목'},
             'criterion':{'specification','specifications','acceptancecriteria','기준'},
             'result':{'result','results','결과'}}
    for index,(row,cells) in enumerate(rows[:8]):
        for cell in cells:
            token=re.sub(r'\s+','',cell['text']).casefold()
            for role,labels in aliases.items():
                if token in labels:headings[role].append((index,row,cell))
    if any(len(values)!=1 for values in headings.values()):return [],[]
    _,test_row,test=headings['test'][0];_,criterion_row,criterion=headings['criterion'][0]
    parent_index,parent_row,parent=headings['result'][0]
    first=parent['column'];end=first+parent['span']
    if parent['span']<2 or test['span']!=1 or criterion['span']!=1 or criterion['column']+1!=first:return [],[]
    batches=[]
    for index,(row,cells) in enumerate(rows[:8]):
        if index<=max(value[0] for value in (headings['test'][0],headings['criterion'][0],headings['result'][0])):continue
        children=[c for c in cells if first<=c['column']<end]
        if (len(children)!=parent['span'] or [c['column'] for c in children]!=list(range(first,end))
                or any(c['span']!=1 for c in children)
                or any(c['text'].strip() for c in cells if c['column']<first)):continue
        labels=[re.fullmatch(r'\(\s*([A-Za-z][\w./-]*\d[\w./-]*)\s*\)',_flat(c['text'])) for c in children]
        if all(labels) and len({m[1] for m in labels})==len(labels):batches.append((index,row,children,[m[1] for m in labels]))
    if len(batches)!=1:return [],[]
    batch_index,batch_row,children,labels=batches[0]
    output=[];issues=[]
    def lines(cell):
        value=cell.get('lines')
        if not isinstance(value,list) or not value:return None
        result=[]
        for line in value:
            box=line.get('bbox') if isinstance(line,dict) else None
            if not isinstance(box,(list,tuple)) or len(box)!=4 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in box):return None
            if box[0]>=box[2] or box[1]>=box[3] or not isinstance(line.get('text'),str):return None
            outer=cell.get('bbox')
            if outer and not (outer[0]-1 <= (box[0]+box[2])/2 <= outer[2]+1 and outer[1]-1 <= (box[1]+box[3])/2 <= outer[3]+1):return None
            result.append({'text':line['text'],'bbox':list(box),'cy':(box[1]+box[3])/2})
        return sorted(result,key=lambda line:(line['cy'],line['bbox'][0]))
    def emit(row,tc,cc,values,test_name,criterion_lines=None,result_lines=None,time=None,status='physical_cell'):
        raw_criterion='\n'.join(l['text'] for l in criterion_lines) if criterion_lines is not None else cc['text']
        for child,batch,cell in zip(children,labels,values):
            selected=result_lines.get(child['column']) if result_lines is not None else None
            raw='\n'.join(l['text'] for l in selected) if selected is not None else cell['text']
            ref=_ref(table,row,cell);criterion_ref=_ref(table,row,cc)
            if selected is not None:ref['line_bboxes']=[l['bbox'] for l in selected]
            if criterion_lines is not None:criterion_ref['line_bboxes']=[l['bbox'] for l in criterion_lines]
            subrow=test_name+(f' ({time} minutes)' if time is not None else '')
            ref['subrow']=subrow;criterion_ref['subrow']=subrow
            unit='%' if '%' in raw or '%' in raw_criterion else ''
            numeric=re.fullmatch(rf'\s*({_NUMBER})\s*%\s*',raw)
            control={'id':'pdq_'+_digest([table.get('document_id'),ref,raw]),
                     'document_id':table.get('document_id',''),'document_name':table.get('document_name',''),
                     'topic':'quality_control','entity':_table_entity(table),'attribute':test_name,'test':test_name,
                     'criterion':raw_criterion,'result':raw,'raw':raw,'value':raw,'unit':unit,
                     'numeric_value':float(numeric[1]) if numeric else None,'batch':batch,
                     'source_ref':ref,'source_text':raw,'criterion_source_ref':criterion_ref,
                     'batch_source_ref':_ref(table,batch_row,child),'parameter_source_ref':_ref(table,row,tc),
                     'header_source_ref':_ref(table,parent_row,parent),'record_scope':'source_batch_comparison',
                     'record_kind':'quality_leaf_observation','row_split_status':status,'comparison':'unassessed',
                     'verification_required':True,'context':{'caption':table.get('caption',''),
                        'approved_specification_inferred':False,'regulatory_conclusion':None},'notes':[]}
            if time is not None:control.update(time=time,time_unit='minute')
            if ref.get('ocr') or ref.get('verification')=='ocr_unverified':control['source_verification']='ocr_unverified'
            output.append(control)
    for row,cells in rows[batch_index+1:]:
        mapping={c['column']:c for c in cells}
        tc=mapping.get(test['column']);cc=mapping.get(criterion['column']);values=[mapping.get(c['column']) for c in children]
        if (not tc or not cc or not tc['text'].strip() or tc['span']!=1 or cc['span']!=1
                or not cc['text'].strip() or any(c is None or c['span']!=1 for c in values)):continue
        if not _x_matches(tc,test) or not _x_matches(cc,criterion) or any(not _x_matches(value,child) for value,child in zip(values,children)):
            issues.append({'reason':'quality_column_bbox_mismatch','source_ref':deepcopy(row['source_ref']),'raw_row':deepcopy(row)})
            continue
        label_lines=lines(tc);criterion_lines=lines(cc);value_lines={c['column']:lines(c) for c in values}
        proved=False
        if label_lines and criterion_lines and all(value_lines.values()):
            # A literal '-' aligned with the first label proves a parent group,
            # avoiding the common error of treating wrapped labels as children.
            parent_marker=(len(label_lines)>1 and criterion_lines[0]['text'].strip()=='-'
                           and abs(label_lines[0]['cy']-criterion_lines[0]['cy'])<=6)
            if parent_marker:
                candidates=[];used={c['column']:[] for c in values};used_criteria=[]
                for index,label in enumerate(label_lines[1:],1):
                    low=(label_lines[index-1]['cy']+label['cy'])/2
                    high=(label['cy']+label_lines[index+1]['cy'])/2 if index+1<len(label_lines) else float('inf')
                    cl=[l for l in criterion_lines[1:] if low<=l['cy']<high]
                    vl={col:[l for l in ls if low<=l['cy']<high] for col,ls in value_lines.items()}
                    if not cl or not all(vl.values()):break
                    candidates.append((label,cl,vl))
                    used_criteria.extend(cl)
                    for col,ls in vl.items():used[col].extend(ls)
                else:
                    if used_criteria==criterion_lines[1:] and all(used[col]==ls for col,ls in value_lines.items()):
                        for label,cl,vl in candidates:emit(row,tc,cc,values,label_lines[0]['text']+' · '+label['text'],cl,vl,status='line_bbox_child')
                        proved=True
            elif len(label_lines)==1:
                # Repeated explicit duration-bearing criteria can prove paired
                # 15/60-minute result lines; no duration is inferred by order.
                starts=[i for i,l in enumerate(criterion_lines) if re.match(r'^(?:Not\s+(?:less|more)\s+than|NLT|NMT|[<>≤≥])',l['text'],re.I)]
                if len(starts)>=2 and starts[0]==0:
                    chunks=[];used={c['column']:[] for c in values};times=[]
                    for index,start in enumerate(starts):
                        cl=criterion_lines[start:starts[index+1] if index+1<len(starts) else len(criterion_lines)]
                        match=re.findall(r'(\d+(?:\.\d+)?)\s*min(?:ute)?s?\b',_flat(' '.join(l['text'] for l in cl)),re.I)
                        if len(match)!=1 or match[0] in times:break
                        low=min(l['bbox'][1] for l in cl)-1;high=max(l['bbox'][3] for l in cl)+1
                        vl={col:[l for l in ls if low<=l['cy']<=high] for col,ls in value_lines.items()}
                        if not all(vl.values()):break
                        times.append(match[0]);chunks.append((cl,vl,match[0]))
                        for col,ls in vl.items():used[col].extend(ls)
                    else:
                        if all(used[col]==ls for col,ls in value_lines.items()):
                            for cl,vl,time in chunks:emit(row,tc,cc,values,tc['text'],cl,vl,time,status='line_bbox_explicit_duration')
                            proved=True
                elif len(starts)<2:
                    emit(row,tc,cc,values,tc['text'],criterion_lines,value_lines,status='physical_wrapped_cell')
                    proved=True
        if not proved:
            multiline=any('\n' in c['text'] for c in [tc,cc,*values])
            emit(row,tc,cc,values,tc['text'],status='raw_multiline' if multiline else 'physical_cell')
            if multiline:issues.append({'reason':'quality_multiline_layout_unresolved','source_ref':deepcopy(row['source_ref']),
                                        'raw_row':deepcopy(row),'comparison':'unassessed'})
    return output,issues


def extract_pdf_dissolution(source, *, document_id='', document_name=''):
    """Return all unshifted slots, reported pair f2 and explicit limitations.

    Inputs may be an inventory (``items``), a table entry (``units``/``rows``),
    a list of table entries or one document's native PDF unit list. No source
    values, existing metrics or inventory blocks are changed.
    """
    result={'dissolution_points':[],'similarity_factors':[],'quality_controls':[],'issues':[],
            'coverage':{'tables_considered':0,'dissolution_tables':0,'recognized_slots':0,'blank_slots':0}}
    for table in _tables(source,document_id,document_name):
        result['coverage']['tables_considered']+=1
        rows=_rows(table)
        if not rows:
            raw_rows=table.get('units') or table.get('rows') or []
            raw_text='\n'.join(str(row.get('text',' '.join(map(str,row.get('cells',[]))))) for row in raw_rows if isinstance(row,dict))
            if re.search(r'\bTime\b|Test\s*Items|Average\s+dissolution',raw_text,re.I):
                result['issues'].append({'reason':'table_geometry_unresolved','source_ref':deepcopy(table.get('source_ref',{})),
                                         'raw_rows':deepcopy(raw_rows),'comparison':'unassessed'})
            continue
        quality,quality_issues=_quality_leaves(table,rows)
        result['quality_controls'].extend(quality);result['issues'].extend(quality_issues)
        headers=[]
        for index,(row,cells) in enumerate(rows[:5]):
            timed=[];has_time_label=any(re.search(r'\btime\b.*\bmin',_flat(c['text']),re.I) for c in cells)
            for cell in cells:
                match=_TIME.fullmatch(_flat(cell['text']))
                if match and (match[2] or has_time_label):timed.append((cell,match))
            if len(timed)>=2:
                values=[float(match[1]) for _,match in timed]
                columns=[cell['column'] for cell,_ in timed]
                if (all(c['span']==1 for c,_ in timed) and values==sorted(set(values))
                        and columns==list(range(columns[0],columns[-1]+1))):headers.append((index,row,cells,timed))
        if len(headers)!=1:continue
        header_index,header_row,header_cells,timed=headers[0]
        first,last=timed[0][0]['column'],timed[-1][0]['column']
        f_headers=[c for c in header_cells if _F2.fullmatch(_flat(c['text']))]
        if len(f_headers)>1:continue
        # Every column at/after the first time must be a declared time or f2.
        if any(c['column']>=first and c not in [t[0] for t in timed]+f_headers for c in header_cells):continue
        unit,unit_ref,unit_text=_unit_declaration(table,rows[:header_index+1])
        average_sd=any(re.search(r'(?:average|mean).{0,80}(?:±|\+\s*/\s*-).{0,12}(?:SD|standard deviation)',
                                  _flat(c['text']),re.I) for _,cs in rows[:header_index+1] for c in cs)
        caption_medium,batches=_caption_context(table)
        active_media={};data_rows=[]
        result['coverage']['dissolution_tables']+=1
        table_source=deepcopy(table.get('source_ref',header_row['source_ref']))
        def issue(reason,row=None,**extra):
            result['issues'].append({'reason':reason,'source_ref':deepcopy(row.get('source_ref',{})) if row else table_source,
                                     'raw_row':deepcopy(row) if row else None,**extra})
        if not unit:issue('dissolution_unit_not_explicit_in_table_or_caption')
        for row,cells in rows[header_index+1:]:
            mapping={cell['column']:cell for cell in cells}
            if any(column not in mapping or mapping[column]['span']!=1 for column in range(first,last+1)):
                issue('timepoint_grid_gap_or_merge',row);continue
            if any(not _x_matches(mapping[c['column']],c) for c,_ in timed):
                issue('timepoint_column_bbox_mismatch',row);continue
            leading=[c for c in cells if c['column']<first]
            series_cells=[c for c in leading if _flat(c['text']) and not _medium(c['text'])]
            if len(series_cells)>1 or any(c['span']!=1 for c in series_cells):
                issue('ambiguous_series_header',row);continue
            medium=caption_medium;medium_ref=None
            for cell in leading:
                literal=_medium(cell['text'])
                if literal:
                    medium=literal;medium_ref=_ref(table,row,cell)
                    active_media[cell['column']]=(medium,medium_ref)
                elif not cell['text'].strip() and cell.get('merge')=='continue' and cell['column'] in active_media:
                    medium,medium_ref=active_media[cell['column']]
                elif cell['text'].strip():active_media.pop(cell['column'],None)
            series=_flat(series_cells[0]['text']) if series_cells else ('Reference' if re.search(r'\breference\b',table.get('caption',''),re.I) else 'Reported profile')
            if not leading or not any(c['text'].strip() for c in leading):
                issue('missing_series_or_medium_label',row);continue
            role='Test' if re.fullmatch(r'test(?:\s+drug)?',series,re.I) else 'Reference' if re.fullmatch(r'ref\.?|reference',series,re.I) else ''
            assignment=batches.get(role)
            data_rows.append((row,cells))
            for time_cell,time_match in timed:
                cell=mapping[time_cell['column']];raw=cell['text']
                value=re.fullmatch(_NUMBER,_flat(raw))
                mean_sd=re.fullmatch(rf'\s*({_NUMBER})\s*(?:±|\+\s*/\s*-)\s*({_NUMBER})\s*',raw)
                ref=_ref(table,row,cell)
                context={'caption':table.get('caption',''),'time_header_source_ref':_ref(table,header_row,time_cell),
                         'series_source_ref':_ref(table,row,series_cells[0]) if series_cells else medium_ref,
                         'medium_source_ref':deepcopy(medium_ref),'unit_source_ref':deepcopy(unit_ref),
                         'unit_source_text':unit_text,'scope':'source_dissolution_table','n':None,
                         'calculation_performed':False,'regulatory_conclusion':None}
                if assignment:
                    context['batch_as_stated']=assignment[1]
                    context['batch_source_ref']=deepcopy(table.get('caption_source_ref',{}))
                point={'id':'pds_'+_digest([table.get('document_id',document_id),ref,raw]),
                       'document_id':table.get('document_id',document_id),'document_name':table.get('document_name',document_name),
                       'topic':'comparative_dissolution','entity':_table_entity(table),'attribute':'average_dissolution_rate' if average_sd else 'dissolution_rate',
                       'value':raw,'raw':raw,'result':raw,'unit':unit,'series':series,'batch':assignment[0] if assignment else '',
                       'medium':medium,'time':time_match[1],'time_raw':time_cell['text'],'time_unit':'minute',
                       'numeric_value':float(value[0]) if value else None,
                       'source_ref':ref,'source_text':raw,'context':context,'comparison':'unassessed',
                       'verification_required':True,'notes':[]}
                if average_sd:
                    point.update(mean=float(mean_sd[1]) if mean_sd else float(value[0]) if value else None,
                                 sd=float(mean_sd[2]) if mean_sd else None,
                                 mean_raw=mean_sd[1] if mean_sd else value[0] if value else '',
                                 sd_raw=mean_sd[2] if mean_sd else '')
                if ref.get('ocr') or ref.get('verification')=='ocr_unverified':point['source_verification']='ocr_unverified'
                if raw=='':point['notes'].append('Explicit blank physical cell; no value shifted or filled')
                elif mean_sd and not average_sd:point['notes'].append('Unlabelled ± expression retained without asserting mean or SD')
                result['dissolution_points'].append(point)
        if f_headers:
            fh=f_headers[0];f_values=[]
            for row,cells in data_rows:
                found=[c for c in cells if c['column']==fh['column'] and c['span']==fh['span']]
                if len(found)!=1:break
                f_values.append((row,found[0]))
            nonempty=[(r,c) for r,c in f_values if c['text'].strip()]
            continuation=[c for _,c in f_values if not c['text'].strip() and c.get('merge')=='continue']
            if (len(data_rows)==2 and len(f_values)==2 and len(nonempty)==1 and len(continuation)==1
                    and re.fullmatch(_NUMBER,_flat(nonempty[0][1]['text']))):
                row,cell=nonempty[0];ref=_ref(table,row,cell)
                result['similarity_factors'].append({'id':'pdf2_'+_digest([table.get('document_id',document_id),ref,cell['text']]),
                    'document_id':table.get('document_id',document_id),'document_name':table.get('document_name',document_name),
                    'topic':'comparative_dissolution','entity':_table_entity(table),'attribute':'reported_similarity_factor_f2',
                    'value':cell['text'],'raw':cell['text'],'unit':'','numeric_value':float(_flat(cell['text'])),
                    'source_ref':ref,'source_text':cell['text'],'comparison':'unassessed','calculated':False,
                    'verification_required':True,
                    'context':{'scope':'pair','medium':caption_medium,'caption':table.get('caption',''),
                               'time_headers':[c['text'] for c,_ in timed],
                               'paired_row_refs':[deepcopy(r['source_ref']) for r,_ in data_rows],
                               'header_source_ref':_ref(table,header_row,fh),'n':None,'calculation_conditions':None,
                               'regulatory_conclusion':None,'approved_specification_inferred':False},
                    'notes':['Reported merged pair-level f2 only; no calculation or equivalence judgement']})
                if any(r.get('source_ref',{}).get('ocr') or r.get('source_ref',{}).get('verification')=='ocr_unverified'
                       for r in [row,header_row]):
                    result['similarity_factors'][-1]['source_verification']='ocr_unverified'
            else:issue('f2_pair_scope_not_proven_by_physical_merge',raw_f2_cells=[{'source_ref':_ref(table,r,c),'raw':c['text']} for r,c in f_values])
    result['coverage']['recognized_slots']=len(result['dissolution_points'])
    result['coverage']['blank_slots']=sum(point['raw']=='' for point in result['dissolution_points'])
    return result
