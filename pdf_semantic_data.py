"""Common structured PDF data assembled only from uploaded source evidence.

No file I/O or case-specific fixtures. The source inventory remains lossless;
structured fields are a second, explicitly scoped navigation layer.
"""
from copy import deepcopy
from hashlib import sha256
import json

from pdf_semantic_materials import extract_material_data
from pdf_semantic_manufacturing import extract_manufacturing_data
from pdf_semantic_dissolution import extract_pdf_dissolution

SEMANTIC_BUILD = 'pdf-semantic-2026-12-11.1'


def _key(value):
    ref = value.get('source_ref', {})
    return (value.get('document_id', ''), *[ref.get(k) for k in ('format', 'part', 'sheet', 'page', 'table', 'row')])


def _literal(fact):
    for key in ('value_raw', 'raw', 'value', 'result'):
        if key in fact:
            return '' if fact[key] is None else str(fact[key])
    return ''


def build_pdf_semantic_data(inventory, *, composition=None):
    # These parsers use native physical PDF geometry; Word/Excel retain their
    # established extraction paths and are not relabelled as PDF evidence.
    pdf = {**inventory, 'items': [i for i in inventory.get('items', []) if i.get('source_ref', {}).get('format') == 'pdf'],
           'running_metadata': [i for i in inventory.get('running_metadata', []) if i.get('source_ref', {}).get('format') == 'pdf']}
    materials = extract_material_data(pdf)
    manufacturing = extract_manufacturing_data(pdf, composition=composition)
    dissolution = extract_pdf_dissolution(pdf)
    locations = {_key({**u, 'document_id': i.get('document_id', '')}): u.get('location', i.get('location', ''))
                 for i in pdf['items'] for u in i.get('units', [])}
    facts = []

    def add(rows, category, family):
        for original in rows:
            fact = deepcopy(original)
            fact.update(category=category, source_family=family, value_raw=_literal(original))
            fact['location'] = fact.get('location') or locations.get(_key(fact), '')
            fact.setdefault('comparison', 'unassessed')
            facts.append(fact)

    excipient_ids = {f['id'] for f in materials.get('properties', [])}
    for fact in materials.get('facts', []):
        add([fact], 'excipients' if fact.get('entity_role') == 'excipient' or fact['id'] in excipient_ids else 'api', 'materials')
    groups = {'formulations': 'formula', 'formula_sheets': 'formula', 'manufacturing_steps': 'manufacturing',
              'process_parameters': 'manufacturing', 'in_process_controls': 'physical', 'equipment_changes': 'manufacturing',
              'finished_properties': 'physical', 'candidates': 'formula'}
    for group, category in groups.items():
        add(manufacturing.get(group, []), category, group)
    add(dissolution['quality_controls'], 'quality', 'quality_controls')
    add(dissolution['dissolution_points'], 'dissolution', 'dissolution_points')
    add(dissolution['similarity_factors'], 'dissolution', 'similarity_factors')
    return {'schema_version': SEMANTIC_BUILD, 'materials': materials, 'manufacturing': manufacturing,
            'dissolution': dissolution, 'facts': facts,
            'coverage': {'structured_fields': len(facts), 'by_category': {k: sum(f['category'] == k for f in facts) for k in dict.fromkeys(f['category'] for f in facts)},
                         'excipients': len(materials.get('excipients', [])), 'dissolution_slots': len(dissolution['dissolution_points']),
                         'blank_dissolution_slots': dissolution['coverage']['blank_slots'],
                         'quality_observations': len(dissolution['quality_controls']),
                         'unresolved_candidates': manufacturing.get('candidate_count', 0),
                         'all_source_content_structured': False},
            'limitations': list(materials.get('limitations', [])), 'issues': deepcopy(dissolution['issues'])}


def merge_pdf_quality(quality, inventory):
    """Use proven leaf layout in the test catalogue; retain original groups.

    Replacement is confined to an existing source row with exactly matching
    batch sets. Unresolved rows and all unrelated controls remain unchanged.
    This does not perform a specification join or recalculate comparisons.
    """
    data = deepcopy(quality)
    originals = quality.get('controls', [])
    candidates = inventory.get('structured_data', {}).get('dissolution', {}).get('quality_controls', [])
    grouped = {}
    for leaf in candidates:
        if leaf.get('row_split_status') in {'line_bbox_child', 'line_bbox_explicit_duration'}:
            grouped.setdefault(_key(leaf), []).append(leaf)
    old_groups = {}
    for row in originals:
        old_groups.setdefault(_key(row), []).append(row)
    source_rows = {_key({**u, 'document_id': i.get('document_id', '')}): u
                   for i in inventory.get('items', []) for u in i.get('units', [])}
    replacements = {}
    for key, leaves in grouped.items():
        previous = old_groups.get(key, [])
        if not previous or set(r.get('batch') for r in previous) != set(r.get('batch') for r in leaves):
            continue
        scopes = {r.get('record_scope') for r in previous}
        entities = {r.get('entity') for r in previous}
        if len(scopes) != 1 or len(entities) != 1 or key not in source_rows:
            continue
        unit = source_rows[key]
        context_fields = ('source_verification', 'verification_reason', 'comparison_note',
                          'entity_scope_evidence', 'source_scope_note', 'section_id', 'section_code')
        common_context = {}
        for field in context_fields:
            if all(field in old for old in previous) and len({json.dumps(old[field], sort_keys=True, ensure_ascii=False) for old in previous}) == 1:
                common_context[field] = deepcopy(previous[0][field])
        converted = []
        for leaf in leaves:
            ref = deepcopy(unit.get('source_ref', {}))
            ref['subrow'] = leaf['source_ref'].get('subrow', leaf['test'])
            test = leaf['test'] + (f" ({leaf['time']} min)" if leaf.get('time') is not None else '')
            converted.append({**deepcopy(common_context), 'id': leaf['id'], 'metric_id': '', 'test': test, 'criterion': leaf['criterion'],
                              'entity': next(iter(entities)), 'unit': leaf['unit'], 'basis': 'unspecified', 'method': '',
                              'batch': leaf['batch'], 'result': leaf['result'], 'value': None,
                              'record_scope': next(iter(scopes)), 'record_kind': 'batch_comparison_observation',
                              'document_id': leaf['document_id'], 'document_name': leaf['document_name'],
                              'location': unit.get('location', ''), 'source_ref': ref,
                              'result_source_ref': deepcopy(leaf['source_ref']),
                              'criterion_source_ref': deepcopy(leaf['criterion_source_ref']),
                              'parameter_source_ref': deepcopy(leaf['parameter_source_ref']),
                              'header_source_ref': deepcopy(leaf['header_source_ref']),
                              'batch_source_ref': deepcopy(leaf['batch_source_ref']),
                              'excerpt': unit.get('text', ''), 'comparison': 'unassessed',
                              'verification_required': True, 'row_split_status': leaf['row_split_status']})
        replacements[key] = converted
    seen = set()
    rows = []
    for original in originals:
        key = _key(original)
        if key in replacements:
            if key not in seen:
                rows.extend(replacements[key]); seen.add(key)
        else:
            rows.append(deepcopy(original))
    data['controls'] = rows
    if replacements:
        data['compound_source_controls'] = [deepcopy(r) for r in originals if _key(r) in replacements]
    return data


def dissolution_plot_rows(points):
    """Numeric plotting rows with explicit breaks at each blank source slot."""
    groups = {}
    for point in points:
        ref = point.get('source_ref', {})
        key = (point.get('document_id'), ref.get('page'), ref.get('table'), ref.get('row'), point.get('medium'), point.get('series'), point.get('batch'), point.get('unit'))
        groups.setdefault(key, []).append(point)
    output = []
    for key, group in groups.items():
        segment = 0
        for point in sorted(group, key=lambda p: float(p['time'])):
            value = point.get('mean', point.get('numeric_value'))
            if value is None:
                segment += 1
                continue
            label = ' · '.join(str(point.get(k)) for k in ('series', 'batch') if point.get(k))
            item = {'time': float(point['time']), 'value': value, 'series': label, 'medium': point.get('medium', ''),
                    'raw': point['raw'], 'unit': point.get('unit', ''), 'point_id': point.get('id'),
                    'segment': sha256(json.dumps([key, segment], ensure_ascii=False).encode()).hexdigest()[:16]}
            if point.get('sd') is not None:
                item.update(low=value-point['sd'], high=value+point['sd'])
            output.append(item)
    return output


def dissolution_axis_domains(points):
    """Share axes across media and retain the extent of blank time columns."""
    times = [float(p['time']) for p in points]
    values = [value for row in dissolution_plot_rows(points) for value in
              (row['value'], row.get('low', row['value']), row.get('high', row['value']))]
    return {'time': [min(times), max(times)] if times else None,
            'value': [min(0., min(values)), max(1., max(values)*1.04)] if values else None}


def dissolution_datasets(points, visible_ids):
    """Search selects source tables; plots still use every original slot."""
    def key(point):
        ref = point.get('source_ref', {})
        return (point.get('document_id'), ref.get('page'), ref.get('table'), point.get('unit', ''))
    selected = {key(p) for p in points if p.get('id') in visible_ids}
    datasets = {}
    for point in points:
        namespace = key(point)
        if namespace in selected:
            datasets.setdefault(namespace, []).append(point)
    return datasets
