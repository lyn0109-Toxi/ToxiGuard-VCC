"""Conservative manufacturing fields from a source-preserving PDF inventory.

No I/O, product-specific dictionaries or source-value corrections occur here.
Structured fields retain literal cells; unresolved layouts remain candidates.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re


_GROUPS = ('formulations', 'formula_sheets', 'manufacturing_steps', 'process_parameters',
           'in_process_controls', 'equipment_changes', 'finished_properties', 'candidates')
_ALIASES = {
    'test': {'test', 'testitems', 'testitem', 'item', 'parameter', '시험항목', '항목'},
    'criterion': {'criteria', 'criterion', 'specification', 'specifications', 'acceptancecriteria', '기준', '규격'},
    'sample': {'sample', 'samples', 'sampleamount', '검체', '검체수'},
    'frequency': {'time', 'frequency', '시험주기', '주기'},
    'equipment': {'equipments', 'equipment', '기기', '장비'},
    'remarks': {'remarks', '비고'},
    'before': {'before', '변경전'}, 'after': {'after', '변경후'},
    'control': {'inprocesscontrol', '공정관리'},
    'principles': {'equipmentdesignandoperatingprinciples'},
    'function': {'function', 'role', '역할', '기능'},
    'ratio': {'contentratio', 'contentratio%', '조성비'},
}
_STEP = re.compile(r'^\s*Step\s*\.?\s*(\d+)\s*[. ]\s*(\S[^\n]*)$', re.I)
_UNNUMBERED_STEP = re.compile(r'^\s*Step\s*\.\s*([A-Za-z][^\n]*)$', re.I)
_AMOUNT_HEADER = re.compile(r'^(?:amount|quantity)\s*\(\s*(mg|mcg|[uµμ]g|g|kg|mL)\s*\)\s*(?:/\s*(tablets?|capsules?|units?))?$', re.I)
_MASS = re.compile(r'(?P<value>(?:[<>≤≥]=?\s*)?[+\-−]?\d[\d,.]*(?:\s*(?:[–—~±-]|to)\s*\d[\d,.]*)?(?:\s*\(\s*\d[\d,.]*\s*[~–-]\s*\d[\d,.]*\s*\))?\s*(?P<unit>mL/min|kgf|mmHg|rpm|hours?|hrs?|minutes?|mins?|min|seconds?|secs?|sec|tablets?|capsules?|sheets?|units?|times|°C|℃|kg|mg|mcg|µg|μg|mL|cm|mm|mesh|kb|g|L|%))(?![A-Za-z])', re.I)
_INPUT = re.compile(r'(?P<entity>[A-Za-z][A-Za-z ()/\-]{2,80}?)\s*[.…]*\s*(?P<value>\d+(?:\.\d+)?\s*(?P<unit>kg|mg|g))\b')
_ROLE = re.compile(r'^(?:drug substance|active ingredient|API|binder|disintegrant|lubricant|coating agent|filler|excipient|glidant|diluent)$', re.I)
_NUMERIC = re.compile(r'^\s*[<>≤≥=]?\s*\d[\d.,]*(?:\s*[–~±-]\s*\d[\d.,]*)?\s*$')
_BATCH = re.compile(r'^\(?[A-Z][A-Z0-9-]{1,30}\d[A-Z0-9-]*\)?$')


def _norm(text):
    return re.sub(r'[\s().,:/-]+', '', str(text)).lower()


def _cells(unit):
    """Prefer literal unit cells; legacy geometry is accepted without repairs."""
    if unit.get('truncated') or unit.get('complete') is False:
        return []
    raw = unit.get('source_cells')
    if not isinstance(raw, list):
        ref = unit.get('source_ref', {})
        values = ref.get('raw_cell_texts', unit.get('text', '').split('\t'))
        grid, boxes = ref.get('grid_cells', []), ref.get('cell_bboxes', [])
        if len(values) != len(grid) or len(boxes) != len(grid):
            return []
        raw = [{**cell, 'text': value, 'bbox': box} for cell, value, box in zip(grid, values, boxes)]
    result = []
    for cell in raw:
        if not isinstance(cell, dict) or type(cell.get('column')) is not int:
            return []
        span = cell.get('span', 1)
        if type(span) is not int or span < 1:
            return []
        result.append({**deepcopy(cell), 'span': span, 'text': cell.get('text') if isinstance(cell.get('text'), str) else '',
                       'raw_is_null': cell.get('text') is None})
    return result


def _box(cell):
    box = cell.get('bbox')
    return box if isinstance(box, (list, tuple)) and len(box) == 4 and all(isinstance(n, (int, float)) for n in box) and box[0] < box[2] else None


def _match(label, cells, *, strict=False):
    box = _box(label)
    if box:
        if strict:
            found = [cell for cell in cells if _box(cell) and abs(cell['bbox'][0] - box[0]) <= 2 and abs(cell['bbox'][2] - box[2]) <= 2]
        else:
            center = (box[0] + box[2]) / 2
            found = [cell for cell in cells if _box(cell) and cell['bbox'][0] <= center < cell['bbox'][2]]
    else:
        found = [cell for cell in cells if (cell['column'], cell['span']) == (label['column'], label['span'])]
    if not found and not strict:
        found = [cell for cell in cells if not _box(cell) and (cell['column'],cell['span']) == (label['column'],label['span'])]
    return found[0] if len(found) == 1 else None


def _header(unit):
    cells = _cells(unit)
    roles = {}
    for cell in cells:
        token = _norm(cell['text'])
        role = next((role for role, aliases in _ALIASES.items() if token in aliases), None)
        amount = _AMOUNT_HEADER.fullmatch(cell['text'].strip())
        if amount:
            role = 'amount'
            cell = {**cell, 'amount_unit': amount[1], 'amount_basis': 'per_unit' if amount[2] else 'batch_input' if amount[1].lower() == 'kg' else 'amount_basis_unstated', 'dosage_unit': amount[2] or ''}
        if role:
            if role in roles:
                return None
            roles[role] = cell
    text = unit.get('text', '')
    if {'before', 'after'} <= roles.keys():
        kind = 'equipment_changes'
    elif 'amount' in roles and ('function' in roles or 'equipment' in roles or 'remarks' in roles):
        kind = 'formulations' if roles['amount']['amount_basis'] == 'per_unit' else 'formula_sheets'
    elif {'test', 'criterion'} <= roles.keys():
        kind = 'in_process_controls' if 'sample' in roles or 'frequency' in roles else 'finished_properties'
    elif re.match(r'^\s*Formula\s*\t', text, re.I) and len(cells) >= 3:
        kind = 'formulations'
        roles = {f'formula_{i}': cell for i, cell in enumerate(cells[1:]) if cell['text'].strip()}
        if len(roles) < 2:
            return None
    elif len(cells) >= 3 and any(_norm(cell['text']) == 'preoperation' for cell in cells) and any(_norm(cell['text']) == 'coating' for cell in cells):
        kind = 'process_parameters'
        roles = {f'phase_{i}': cell for i, cell in enumerate(cells) if _norm(cell['text']) in {'preoperation', 'coating', 'drying'}}
    else:
        return None
    return {'kind': kind, 'roles': roles, 'unit': unit, 'cells': cells, 'layout': None}


def _reference(item, unit, cell=None):
    ref = deepcopy(unit.get('source_ref', item.get('source_ref', {})))
    if cell:
        ref.update(cell=cell['column'], column=cell['column'], span=cell['span'])
        if _box(cell):
            ref['cell_bbox'] = list(cell['bbox'])
    return ref


def _emit(output, group, item, unit, entity, attribute, value, *, cell=None, header=None, context=None, unit_text='', reason=''):
    ref = _reference(item, unit, cell)
    raw = value if isinstance(value, str) else ''
    ocr = bool(ref.get('ocr') or item.get('ocr_unverified'))
    state = 'source_blank' if raw == '' else 'source_dash' if raw.strip() == '-' else 'extracted'
    if reason:
        state = 'candidate'
    key = [item.get('document_id'), group, ref, entity, attribute, raw]
    fact = {'id': 'pdf_manufacturing_' + sha256(json.dumps(key, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24],
            'type': group, 'entity': entity, 'attribute': attribute, 'value': raw, 'unit': unit_text,
            'context': {'scope': 'as_stated_not_approved_specification', **(context or {})},
            'document_id': item.get('document_id', ''), 'document_name': item.get('document_name', ''),
            'source_ref': ref, 'location': unit.get('location', item.get('location', '')),
            'source_text': unit.get('text', ''), 'status': state,
            'verification': {'status': 'ocr_unverified' if ocr else 'source_unconfirmed', 'required': bool(ocr or reason)},
            'header_refs': [{'text': label['text'], 'source_ref': _reference(item, header['unit'], label)} for label in header['roles'].values()] if header else []}
    if cell:
        fact['context']['source_cell_state'] = 'extractor_null' if cell.get('raw_is_null') else 'blank' if raw == '' else 'literal'
    if reason:
        fact['context']['candidate_reason'] = reason
    if group == 'candidates':
        fact['context']['source_cells'] = [] if unit.get('truncated') or unit.get('complete') is False else deepcopy(unit.get('source_cells', _cells(unit)))
    if header and header.get('continuation'):
        fact['context']['page_continuation'] = deepcopy(header['continuation'])
    output[group].append(fact)
    return fact


def _identity(items):
    """Repeated explicit product plus CTD version; filenames cannot establish it."""
    identities = {}
    pattern = re.compile(r'([^\n\t]{2,180})\t(3\.2\.P\.\d+(?:_[A-Za-z0-9.]+)?)\s*$', re.I)
    for item in items:
        for unit in item.get('units', []):
            match = pattern.search(unit.get('text', ''))
            if match and re.search(r'\d\s*(?:mg|g|mcg)\b', match[1], re.I):
                key = item.get('document_id', ''), unit.get('source_ref', {}).get('page')
                identities.setdefault(key, set()).add((_norm(match[1]), _norm(match[2])))
    return {key: next(iter(value)) for key, value in identities.items() if len(value) == 1}


def _table(output, item, inherited, stage):
    header = None
    units = item.get('units', [])
    if inherited:
        header = deepcopy(inherited)
    batch_labels = {}
    name_sources = []
    for unit in units:
        if unit.get('truncated') or unit.get('complete') is False:
            _emit(output,'candidates',item,unit,'','truncated_table_unit',unit.get('text',''),reason='source_unit_truncated_or_incomplete')
            header = None
            continue
        cells = _cells(unit)
        detected = _header(unit)
        if detected:
            if detected['kind'] == 'finished_properties' and re.search(r'\bIPC\b|in[- ]process control', item.get('caption',''),re.I):
                detected['kind'] = 'in_process_controls'
            header = detected
            continue
        for cell in cells:
            if _BATCH.fullmatch(cell['text'].strip()) and _box(cell):
                batch_labels[(cell['bbox'][0], cell['bbox'][2])] = (cell, unit)
        if not header or not cells:
            if not header and len(cells) == 4 and _ROLE.fullmatch(cells[-1]['text'].strip()) and _NUMERIC.fullmatch(cells[1]['text']):
                _emit(output,'candidates',item,unit,cells[0]['text'],'headerless_formulation_row',unit.get('text',''),
                      context={'intended_type':'formulations','amount_basis':'unassigned'},reason='declared_unit_header_or_column_geometry_not_available')
            continue
        mapped = {role: _match(label, cells, strict=bool(header.get('continuation'))) for role, label in (header.get('layout') or header['roles']).items()}
        targets = [cell for cell in mapped.values() if cell]
        required = {'amount'} if header['kind'] in {'formula_sheets','formulations'} and 'amount' in mapped else set(mapped)
        if any(mapped[role] is None for role in required) or len({(cell['column'], cell['span']) for cell in targets}) != len(targets):
            _emit(output, 'candidates', item, unit, '', 'unresolved_table_row', unit.get('text', ''), header=header,
                  context={'intended_type': header['kind'], 'stage': stage}, reason='header_column_geometry_or_merged_roles_ambiguous')
            continue
        if not header.get('layout') and all(mapped.values()):
            header['layout'] = {role: deepcopy(cell) for role, cell in mapped.items()}
        left = min((_box(cell)[0] for cell in targets if _box(cell)), default=None)
        name_cells = [cell for cell in cells if _box(cell) and left is not None and cell['bbox'][2] <= left + .1]
        parents = []
        if 'test' in mapped:
            name = mapped['test']['text']
        elif name_cells:
            current = [cell for cell in name_cells if cell['text'] and _box(cell)]
            parents = []
            if current:
                left_edge = min(cell['bbox'][0] for cell in current)
                middle = sum((cell['bbox'][1]+cell['bbox'][3])/2 for cell in current)/len(current)
                parents = [(cell,origin) for cell,origin in name_sources
                           if cell['bbox'][2] <= left_edge + .1 and cell['bbox'][1] < middle < cell['bbox'][3]]
            name = ' '.join([cell['text'] for cell,_ in parents] + [cell['text'] for cell in name_cells if cell['text']])
            name_sources.extend((cell,unit) for cell in current)
        else:
            used = {cell['column'] for cell in targets}
            name = next((cell['text'] for cell in cells if cell['column'] not in used and cell['text']), '')
        if not name.strip():
            continue
        kind = header['kind']
        if kind == 'finished_properties' and _norm(header['roles'].get('test',{}).get('text','')) == 'item':
            kind = 'process_parameters'
        for role, cell in mapped.items():
            if role == 'test' or cell is None:
                continue
            value = cell['text']
            raw_unit = ''
            if role == 'amount':
                raw_unit = header['roles']['amount']['amount_unit']
            elif role == 'ratio':
                raw_unit = '%' if '%' in header['roles']['ratio']['text'] else ''
            else:
                measures = list(_MASS.finditer(value))
                if len(measures) == 1:
                    raw_unit = measures[0]['unit']
            context = {'stage': stage, 'field_role': role, 'header_label': header['roles'][role]['text']}
            context['measurements'] = [{'value':m['value'],'unit':m['unit']} for m in _MASS.finditer(value)]
            if parents:
                context['merged_entity_refs'] = [_reference(item,origin,parent) for parent,origin in parents]
            if role == 'amount':
                context.update(amount_basis=header['roles'][role]['amount_basis'], dosage_unit=header['roles'][role]['dosage_unit'])
            if role.startswith('formula_'):
                context.update(formula_as_stated=header['roles'][role]['text'], amount_basis='formula_column_as_stated')
            if role.startswith('phase_'):
                context['phase'] = header['roles'][role]['text']
            if kind == 'formulations':
                context['composition_context'] = 'development_formula_as_stated'
            reason = 'numeric_value_without_explicit_unit' if _NUMERIC.fullmatch(value) and not raw_unit and (role == 'criterion' or role.startswith('phase_')) else ''
            if role == 'criterion' and '\n' in name:
                reason = 'multi_parameter_cell_requires_subrow_alignment'
            _emit(output, kind, item, unit, name, header['roles'][role]['text'], value, cell=cell, header=header,
                  context=context, unit_text=raw_unit, reason=reason)
        if header['kind'] == 'finished_properties' and batch_labels:
            for cell in cells:
                box = _box(cell)
                label = next((label for bounds, label in batch_labels.items() if box and abs(bounds[0]-box[0]) <= 2 and abs(bounds[1]-box[2]) <= 2), None)
                if label and cell is not mapped.get('test'):
                    _emit(output, 'finished_properties', item, unit, name, 'reported_result', cell['text'], cell=cell, header=header,
                          context={'stage':stage, 'batch':label[0]['text'], 'batch_source_ref':_reference(item,label[1],label[0]),
                                   'criterion_raw':mapped.get('criterion',{}).get('text','')},
                          reason='multi_parameter_cell_requires_subrow_alignment' if '\n' in name else '')
    return header


def _reuse_composition(output, inventory, composition):
    """Project an existing producer's final-formula records, never rediscover them.

    The producer owns final-formula/page-continuation interpretation. This
    adapter only checks that its document, literal cells and header evidence
    are still present in this inventory. No quantity or ratio is recomputed.
    """
    supplied = composition if isinstance(composition,list) else []
    receipt = {'supplied_components':len(supplied),'adopted_components':0,'projected_fields':0,
               'skipped_components':0,'reasons':{}}
    rows, sources = {}, {}
    for item in inventory.get('items',[]) + inventory.get('running_metadata',[]):
        doc = item.get('document_id','')
        for unit in item.get('units',[]):
            ref = unit.get('source_ref',{})
            sources.setdefault(doc,[]).append(unit)
            if ref.get('table') is not None and ref.get('row') is not None:
                rows[(doc,ref.get('page'),ref.get('table'),ref.get('row'))] = item,unit
    seen = set()
    for record in supplied:
        reason = ''
        if not isinstance(record,dict) or record.get('composition_context') != 'development_final_formula' or record.get('record_kind') != 'development_composition':
            reason = 'other_composition_type'
        elif record.get('evidence_status') != 'source_amount':
            reason = 'upstream_source_amount_not_established'
        if reason:
            receipt['skipped_components'] += 1
            receipt['reasons'][reason] = receipt['reasons'].get(reason,0)+1
            continue
        doc, ref = record.get('document_id',''),record.get('source_ref',{})
        ref = ref if isinstance(ref,dict) else {}
        token = doc,ref.get('page'),ref.get('table'),ref.get('row')
        match = rows.get(token) if doc else None
        if token in seen:
            reason = 'duplicate_source_component'
        elif not match:
            reason = 'source_document_or_row_not_present'
        else:
            item,unit = match
            cells = {cell['column']:cell for cell in _cells(unit)}
            component = cells.get(ref.get('component_cell'))
            fields = [('amount_per_unit','amount_raw','amount_unit','amount_cell'),
                      ('content_ratio','content_ratio_raw','content_ratio_unit','content_ratio_cell'),
                      ('function','function',None,'function_cell')]
            header = record.get('header_evidence',{})
            header = header if isinstance(header,dict) else {}
            htext, href = header.get('text',''),header.get('source_ref',{})
            header_present = (isinstance(htext,str) and bool(htext.strip()) and any(
                not source.get('truncated') and source.get('complete') is not False
                and source.get('source_ref',{}).get('page') == href.get('page')
                and _norm(htext) in _norm(source.get('text','')) for source in sources.get(doc,[])))
            if not component or component['text'].strip() != record.get('component',''):
                reason = 'source_component_cell_mismatch_or_incomplete'
            elif not header_present:
                reason = 'upstream_header_evidence_not_present'
            elif not record.get('amount_unit') or record.get('amount_basis') != 'per_unit':
                reason = 'explicit_per_unit_basis_missing'
            elif any(not isinstance(record.get(value_key),str) or cell_key not in ref
                     or ref[cell_key] not in cells or cells[ref[cell_key]]['text'].strip() != record[value_key]
                     for _,value_key,_,cell_key in fields):
                reason = 'upstream_literal_field_does_not_match_current_cell'
            if not reason:
                seen.add(token)
                for attribute,value_key,unit_key,cell_key in fields:
                    cell = cells[ref[cell_key]]
                    context = {'composition_context':'development_final_formula','amount_basis':'per_unit',
                               'structured_by':'ctd_development_composition','projection':'existing_composition',
                               'upstream_record_id':record.get('id',''),'component_as_stated':record['component'],
                               'function_as_stated':record['function'],'content_ratio_raw':record['content_ratio_raw'],
                               'upstream_source_ref':deepcopy(ref)}
                    for key in ('development_context_evidence','formula_total_evidence','page_continuation_evidence'):
                        if key in record:
                            context[key] = deepcopy(record[key])
                    fact = _emit(output,'formulations',item,unit,record['component'],attribute,cell['text'],
                                 cell=cell,context=context,unit_text=record.get(unit_key,'') if unit_key else '')
                    fact['header_refs'] = [deepcopy(header)]
                    if record.get('verification_required') or record.get('source_verification') == 'ocr_unverified':
                        fact['verification'] = {'status':'ocr_unverified' if record.get('source_verification') == 'ocr_unverified' else 'source_unconfirmed',
                                                'required':True,'inherited_from_upstream':True}
                receipt['adopted_components'] += 1
                receipt['projected_fields'] += len(fields)
        if reason:
            receipt['skipped_components'] += 1
            receipt['reasons'][reason] = receipt['reasons'].get(reason,0)+1
    return receipt


def extract_manufacturing_data(inventory, composition=None):
    """Return source-linked domains, optionally projecting existing final formulas.

    ``composition`` is the existing quality-insights composition list. Its
    declared final-development records supplement, and never erase, candidates.
    """
    output = {name: [] for name in _GROUPS}
    if not isinstance(inventory, dict):
        return {**output, 'facts': [], 'counts': {name: 0 for name in _GROUPS}, 'candidate_count':0, 'schema_version':'pdf_manufacturing_v1'}
    items = inventory.get('items', [])
    items = [item for item in items if isinstance(item,dict)] if isinstance(items,list) else []
    metadata = inventory.get('running_metadata', [])
    metadata = [item for item in metadata if isinstance(item,dict)] if isinstance(metadata,list) else []
    identities = _identity(items + metadata)
    stages, pending, previous_pages = {}, {}, {}
    for item in items[:10000]:
        if item.get('kind') in {'contents','running_header','running_footer'}:
            continue
        doc, page = item.get('document_id',''), item.get('page', item.get('source_ref',{}).get('page'))
        old_page = previous_pages.get(doc)
        adjacent = (bool(doc) and type(page) is int and type(old_page) is int and page == old_page + 1
                    and (doc,page) in identities and identities.get((doc,old_page)) == identities[(doc,page)])
        if page != old_page and not adjacent:
            stages.pop(doc, None)
            pending.pop(doc, None)
        if item.get('kind') == 'table':
            inherited = None
            prior = pending.get(doc)
            if (adjacent and prior and prior.get('layout') and all(_box(cell) for cell in prior['layout'].values())
                    and not any(_header(unit) for unit in item.get('units', []))):
                inherited = deepcopy(prior)
                inherited['continuation'] = {'header_page':old_page,'data_page':page,'same_document':True,
                                             'matching_product_version':True,'geometry':'exact_column_bounds_with_2pt_tolerance'}
            pending[doc] = _table(output,item,inherited,stages.get(doc,''))
        else:
            # A continued table must directly follow its prior table. Prose or
            # a figure on either page cannot silently lend the earlier header.
            pending.pop(doc,None)
            for unit in item.get('units', []):
                if unit.get('truncated') or unit.get('complete') is False:
                    stages.pop(doc,None)
                    continue
                figure = item.get('kind') == 'figure'
                for line_no, line in enumerate(unit.get('text','').splitlines(),1):
                    step = _STEP.fullmatch(line)
                    unnumbered = _UNNUMBERED_STEP.fullmatch(line)
                    if not figure and re.match(r'^\s*(?:Batch size change|Operation parameters change|Evaluation of tablet|3\.2\.P\.\d+\s+Manufacturing Process Development)\b',line,re.I):
                        stages.pop(doc,None)
                    if step and not figure:
                        stages[doc] = step[2]
                        _emit(output,'manufacturing_steps',item,unit,step[2],'step_as_stated',line,
                              context={'step_number_raw':step[1],'source_line':line_no})
                    elif unnumbered and not figure:
                        stages[doc] = unnumbered[1]
                        _emit(output,'manufacturing_steps',item,unit,unnumbered[1],'step_as_stated',line,
                              context={'step_number_raw':'','source_line':line_no})
                    context = {'stage':'' if figure else stages.get(doc,''),'source_kind':'figure_ocr' if figure else 'narrative','source_line':line_no}
                    declared = re.search(r'manufacturing (?:flow|process)|flow (?:scheme|diagram)|operation (?:conditions?|parameters)|coating conditions?',item.get('caption','')+'\n'+item.get('title',''),re.I)
                    manufacturing = bool(declared) if figure else bool(stages.get(doc)) or bool(declared)
                    measures = [{'value':m['value'],'unit':m['unit']} for m in _MASS.finditer(line)]
                    if figure and re.search(r'\b(?:tablets?|capsules?)\b',line,re.I) and not re.search(r'\b(?:coating|tableting|compression|mixing|drying|sizing|filling)\b',line,re.I):
                        continue
                    if manufacturing and measures:
                        _emit(output,'process_parameters',item,unit,'' if figure else stages.get(doc,''),'condition_as_stated',line,
                              context={**context,'measurements':measures}, unit_text=measures[0]['unit'] if len(measures)==1 else '')
                    if not figure and re.search(r'dispens|binding|binder|knead|granulat|blending',stages.get(doc,''),re.I):
                        for match in _INPUT.finditer(line):
                            entity = re.sub(r'^(?:put|transfer|and|of|then)\s+','',match['entity'].strip(),flags=re.I)
                            if not entity or entity.casefold() in {'the','a','an','and','amount','quantity','target'}:
                                continue
                            _emit(output,'formula_sheets',item,unit,entity,'narrative_input_as_stated',match['value'],
                                  context={**context,'amount_basis':'batch_input_as_stated','source_character_span':list(match.span())},unit_text=match['unit'])
        previous_pages[doc] = page
    projection = _reuse_composition(output,{'items':items,'running_metadata':metadata},composition)
    seen = set()
    for group in _GROUPS:
        unique = []
        for fact in output[group]:
            if fact['id'] not in seen:
                seen.add(fact['id']); unique.append(fact)
        output[group] = unique
    output['facts'] = [fact for group in _GROUPS for fact in output[group]]
    output['counts'] = {group:len(output[group]) for group in _GROUPS}
    output['candidate_count'] = sum(fact['status']=='candidate' for fact in output['facts'])
    output['composition_projection'] = projection
    output['schema_version'] = 'pdf_manufacturing_v1'
    return output
