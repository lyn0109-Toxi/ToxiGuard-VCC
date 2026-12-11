"""Literal, source-linked dissolution similarity factors; no BE judgement."""
from copy import deepcopy
import re

_F2 = re.compile(r"^(?:f\s*\(?\s*2\s*\)?|similarity factor\s*2)$", re.I)
_PROSE = re.compile(r"\b(?:dissolution|similarity)\s+factor\s*2\s*(?:was|is|of|[:=])\s*(\d{1,3}(?:\.\d+)?)\b", re.I)
_NUMBER = re.compile(r"^\d{1,3}(?:\.\d+)?$")


def _grid_shape(grid, width):
    if len(grid) != width:
        return None
    if any(cell.get('column') != index+1 or cell.get('span') != 1 for index,cell in enumerate(grid)):
        return None
    return [(cell['column'],cell['span']) for cell in grid]


def _record(section, row, raw, **extra):
    ref = deepcopy(row.get('source_ref', {}))
    return {'record_kind':'reported_similarity_factor', 'value':float(raw), 'raw_value':raw,
            'text':'f2 = '+raw, 'document_id':section.get('document_id',''),
            'document_name':section.get('document_name',''), 'section_id':section.get('id',''),
            'section_code':section.get('code',''), 'location':row.get('location',section.get('location','')),
            'source_ref':ref, 'excerpt':row.get('text',''), 'comparison':'unassessed',
            'verification_required':bool(ref.get('ocr')), **extra}


def reported_similarity_factors(sections):
    """Read explicit prose or an unambiguous two-series Time/F(2) table.

    A factor printed on a reference row belongs to the reported pair, never to
    that row alone. Neither numerical similarity nor in-vivo BE is inferred.
    """
    tables, prose, seen = {}, [], set()
    for section in sections[:500]:
        if section.get('kind') == 'toc' or section.get('evidence_status') in {'toc_only','heading_only','cross_reference_only'}:
            continue
        for unit in (section.get('source_units') or section.get('line_sources') or [])[:2000]:
            if unit.get('truncated') or unit.get('complete') is False:
                continue
            ref = unit.get('source_ref', {})
            token = (section.get('document_id'),str(ref),unit.get('text',''))
            if token in seen:
                continue
            seen.add(token)
            if ref.get('format') == 'pdf' and all(type(ref.get(k)) is int for k in ('page','table','row')):
                key = (section.get('document_id'),ref['page'],ref['table'])
                tables.setdefault(key,[]).append((section,unit))
            else:
                for match in _PROSE.finditer(unit.get('text','')[:30000]):
                    if float(match[1]) <= 100:
                        prose.append(_record(section,unit,match[1],extraction_kind='explicit_prose'))
    output = []
    for members in tables.values():
        members.sort(key=lambda member:member[1]['source_ref']['row'])
        for index,(section,header) in enumerate(members):
            cells = header.get('text','').split('\t')
            if len(cells) < 4 or not re.fullmatch(r'Time\s*\(\s*(?:minutes?|min)\s*\)',cells[0].strip(),re.I) or not _F2.fullmatch(cells[-1].strip()):
                continue
            if not all(_NUMBER.fullmatch(cell.strip()) for cell in cells[1:-1]):
                continue
            rows = members[index+1:]
            if len(rows) != 2:
                continue
            series, factors = [], []
            valid = True
            for row_section,row in rows:
                values = row.get('text','').split('\t')
                grid = row.get('source_ref',{}).get('grid_cells',[])
                header_grid = header.get('source_ref',{}).get('grid_cells',[])
                if (len(values) != len(cells) or not values[0].strip()
                    or not all(_NUMBER.fullmatch(value.strip()) for value in values[1:-1])
                    or _grid_shape(grid,len(cells)) is None
                    or _grid_shape(grid,len(cells)) != _grid_shape(header_grid,len(cells))
                    or any(cell.get('vertical_merge') for cell in grid[:-1])):
                    valid = False
                    break
                series.append(values[0].strip())
                if values[-1].strip():
                    if not _NUMBER.fullmatch(values[-1].strip()) or float(values[-1]) > 100:
                        valid = False
                        break
                    factors.append((row_section,row,values[-1].strip()))
            if not valid or len(factors) != 1 or len(set(series)) != 2 or not any(re.fullmatch(r'Ref(?:erence)?\.?',label,re.I) for label in series):
                continue
            merge = [member[1]['source_ref']['grid_cells'][-1].get('vertical_merge','') for member in rows]
            if merge not in (['',''],['restart','continue']):
                continue
            row_section,row,raw = factors[0]
            output.append(_record(row_section,row,raw,extraction_kind='two_series_table',
                                 pair_labels=series, header_source_ref=deepcopy(header['source_ref']),
                                 pair_source_refs=[deepcopy(member[1]['source_ref']) for member in rows]))
    # Prose repeated beside the same table adds no new factor; table provenance
    # remains primary. Text without a table retains its own literal evidence.
    table_values = {(r['document_id'],r['source_ref'].get('page'),r['value']) for r in output}
    for record in prose:
        if (record['document_id'],record['source_ref'].get('page'),record['value']) not in table_values:
            output.append(record)
    return output[:200]
