"""Conservative tables from segmented horizontal PDF ruling.

Some Word exports draw only each cell's horizontal border as short rectangles.
Their endpoints retain column geometry even though no vertical edge exists.
We use those endpoints, bounded local headers and source word boxes. A candidate
which cannot retain every word in an unambiguous cell is left to body fallback.
No cross-page header or value inference occurs.
"""
from __future__ import annotations

from functools import lru_cache
import re
from statistics import median

_ROLE = re.compile(r"^(?:주성분|부형제|용해보조제|항산화제|안정화제|착색제|보존제|유효성분|active|excipient)$", re.I)
_BARRIER = re.compile(r"^(?:[A-Z]\.(?:\s|$)|\d+(?:\.\d+){2,}[.\s]|(?:표|Table)\s*\d|고찰|결론|Confidential|Page\s+\d)", re.I)
_BATCH = re.compile(r"batch\s*(?:no\.?|number)?|lot\s*(?:no\.?|number)?|배치번호|제조번호", re.I)
_TIME = re.compile(r"\b(?:initial|baseline|\d+(?:\.\d+)?\s*(?:m|months?))\b|\d+\s*개월", re.I)


def _compact(text):
    return re.sub(r"\s+", "", text).casefold()


def _cluster(values, tolerance=2):
    groups = []
    for value in sorted(values):
        if groups and value - groups[-1][-1] <= tolerance:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [sum(group) / len(group) for group in groups]


def _line_words(words):
    lines = []
    for word in sorted(words, key=lambda w: (w['top'], w['x0'])):
        centre = (word['top'] + word['bottom']) / 2
        found = next((line for line in reversed(lines[-4:]) if abs(line['cy'] - centre) <= 3), None)
        if found is None:
            lines.append({'cy': centre, 'words': [word]})
        else:
            found['words'].append(word)
    for line in lines:
        line['words'].sort(key=lambda w: w['x0'])
        line.update(top=min(w['top'] for w in line['words']),
                    bottom=max(w['bottom'] for w in line['words']),
                    text=' '.join(w['text'] for w in line['words']))
    return sorted(lines, key=lambda line: line['top'])


def _word_groups(words, barriers=()):
    """Wrapped text in one column is kept together; row gaps remain separate."""
    output = []
    for line in _line_words(words):
        if (output and line['top'] - output[-1]['bottom'] <= 8
                and not any(output[-1]['bottom'] < boundary < line['top'] for boundary in barriers)):
            previous = output[-1]
            previous['words'].extend(line['words'])
            previous['bottom'] = line['bottom']
            previous['text'] += '\n' + line['text']
            previous['cy'] = (previous['top'] + previous['bottom']) / 2
        else:
            output.append(dict(line))
    return output


def _rulings(page, lines):
    edges = [edge for edge in page.edges if edge.get('orientation') == 'h'
             and edge.get('x1', 0) - edge.get('x0', 0) >= 8]
    groups = []
    for edge in sorted(edges, key=lambda edge: edge['top']):
        if groups and edge['top'] - groups[-1][-1]['top'] <= 2:
            groups[-1].append(edge)
        else:
            groups.append([edge])
    output = []
    for group in groups:
        y = sum(e['top'] for e in group) / len(group)
        # A footer rule carries no table semantics, even when Word also split
        # it into segments at footer tab stops.
        if any(0 <= line['top'] - y <= 22 and re.search(r"confidential|\bpage\s+\d|\d+\s*/\s*\d+", line['text'], re.I)
               for line in lines):
            continue
        segments = []
        for edge in sorted(group, key=lambda e: (e['x0'], e['x1'])):
            interval = (float(edge['x0']), float(edge['x1']))
            if not any(abs(interval[0] - a) < 2 and abs(interval[1] - b) < 2 for a, b in segments):
                segments.append(interval)
        left, right = min(a for a, _ in segments), max(b for _, b in segments)
        coverage = sum(b - a for a, b in segments)
        if right - left >= 100 and coverage >= (right - left) * .8:
            output.append({'y': y, 'left': left, 'right': right, 'segments': segments})
    return output


def _kind(text, first_line):
    token = _compact(text)
    if (('시험항목' in token and ('기준' in token or '규격' in token) and '시험방법' in token)
            or ('test' in token and ('specification' in token or 'acceptancecriter' in token)
                and ('method' in token or 'result' in token))):
        return 'specification'
    if _BATCH.search(text) and len(_TIME.findall(text)) >= 2:
        return 'timepoints'
    if first_line['words'] and _ROLE.fullmatch(first_line['words'][0]['text']):
        return 'composition'
    return None


def _columns(rules, start, end):
    xs = []
    for rule in rules:
        if start['y'] - 1 <= rule['y'] <= end['y'] + 1:
            if abs(rule['left'] - start['left']) > 4 or abs(rule['right'] - start['right']) > 4:
                continue
            xs.extend(x for span in rule['segments'] for x in span)
    xs = _cluster(xs)
    return xs if 3 <= len(xs) <= 25 and all(b - a >= 14 for a, b in zip(xs, xs[1:])) else []


def _column_words(words, xs):
    result = [[] for _ in range(len(xs) - 1)]
    for word in words:
        centre = (word['x0'] + word['x1']) / 2
        index = next((i for i, (a, b) in enumerate(zip(xs, xs[1:])) if a - .5 <= centre <= b + .5), None)
        if index is None or word['x0'] < xs[index] - 2 or word['x1'] > xs[index + 1] + 2:
            return None  # Splitting a word/number at a guessed x boundary is forbidden.
        result[index].append(word)
    return result


def _align_cells(lines, anchors):
    """Partition all source lines using independently printed row-label centres.

    Multiline criteria may start above their vertically centred test label.
    Nearest-line heuristics would wrongly put that first limit in the prior row.
    Ordered whole-cell centre alignment retains every line, or rejects the table.
    """
    if not lines:
        return [[] for _ in anchors]
    if len(lines) > 150 or len(anchors) > 80:
        return None
    font = median(w['bottom'] - w['top'] for line in lines for w in line['words'])

    @lru_cache(None)
    def solve(row, first):
        if row == len(anchors):
            return (0., ()) if first == len(lines) else None
        candidates = []
        empty = solve(row + 1, first)
        if empty is not None:
            candidates.append((empty[0] + 2., (0, *empty[1])))
        lo = anchors[row - 1]['bottom'] - 1 if row else -float('inf')
        hi = anchors[row + 1]['top'] + 1 if row + 1 < len(anchors) else float('inf')
        for last in range(first + 1, min(len(lines), first + 12) + 1):
            group = lines[first:last]
            if group[0]['top'] < lo or group[-1]['bottom'] > hi:
                continue
            centre = (group[0]['top'] + group[-1]['bottom']) / 2
            error = abs(centre - anchors[row]['cy'])
            if error > max(4., font * .7):
                continue
            tail = solve(row + 1, last)
            if tail is not None:
                candidates.append((tail[0] + error / max(1., font) + (last - first - 1) * .01,
                                   (last - first, *tail[1])))
        return min(candidates, key=lambda item: item[0]) if candidates else None

    solution = solve(0, 0)
    if solution is None:
        return None
    result, position = [], 0
    for length in solution[1]:
        result.append(lines[position:position + length])
        position += length
    return result


def _cell_text(lines):
    return ' '.join(line['text'] for line in lines)


def _header_cells(start, xs, words):
    cells, grids, boxes, used = [], [], [], set()
    for left, right in start['segments']:
        a = min(range(len(xs)), key=lambda n: abs(xs[n] - left))
        b = min(range(len(xs)), key=lambda n: abs(xs[n] - right))
        if b <= a or any(col in used for col in range(a, b)):
            continue
        used.update(range(a, b))
        chosen = [w for w in words if left - 2 <= (w['x0'] + w['x1']) / 2 <= right + 2]
        cells.append((a + 1, ' '.join(line['text'] for line in _line_words(chosen))))
        grids.append({'column': a + 1, 'span': b - a, 'vertical_merge': ''})
        boxes.append([xs[a], min((w['top'] for w in chosen), default=start['y']), xs[b],
                      max((w['bottom'] for w in chosen), default=start['y'])])
    if used != set(range(len(xs) - 1)):
        return None
    return cells, grids, boxes


def _table(page, start, end, kind, rules, words, number, table, row_unit):
    xs = _columns(rules, start, end)
    if not xs:
        return None
    inside = [w for w in words if start['y'] <= (w['top'] + w['bottom']) / 2 <= end['y']
              and start['left'] - 1 <= (w['x0'] + w['x1']) / 2 <= start['right'] + 1]
    if not inside:
        return None
    first_line = _line_words(inside)[0]
    if kind == 'composition':
        header_end, header = start['y'], None
    else:
        early_rules = [rule['y'] for rule in rules if start['y'] + 10 < rule['y'] < min(end['y'] - 1, start['y'] + 60)]
        if early_rules:
            header_end = min(early_rules)
        else:
            second = next((line for line in _line_words(inside) if line['top'] > first_line['bottom'] + 3), None)
            if second is None:
                return None
            header_end = (first_line['bottom'] + second['top']) / 2
        header = _header_cells(start, xs, [w for w in inside if (w['top'] + w['bottom']) / 2 < header_end])
        if header is None:
            return None
    data_words = [w for w in inside if (w['top'] + w['bottom']) / 2 >= header_end]
    columns = _column_words(data_words, xs)
    if columns is None:
        return None
    anchor_column = 0
    if kind == 'timepoints':
        time_columns = [g['column'] for (c, text), g in zip(header[0], header[1]) if _TIME.search(text)]
        if not time_columns:
            return None
        first_time = min(time_columns) - 1
        if first_time == 2:
            anchor_column = 1
        elif first_time != 1:
            return None
    anchors = _word_groups(columns[anchor_column], [rule['y'] for rule in rules
                                                  if header_end < rule['y'] < end['y']])
    if not anchors or len(anchors) > 80:
        return None
    partitions, batch_merges = [], {}
    for col, values in enumerate(columns):
        if col == anchor_column:
            partitions.append([[anchor] for anchor in anchors])
            continue
        if kind == 'timepoints' and col == 0 and anchor_column == 1:
            # Batch cells can span printed analyte rows. Only local horizontal
            # rules enclosing one literal batch token establish that grouping.
            borders = [header_end, *[r['y'] for r in rules if header_end + 2 < r['y'] <= end['y'] + 1]]
            assignments = [[] for _ in anchors]
            for top, bottom in zip(borders, borders[1:]):
                row_ids = [i for i, anchor in enumerate(anchors) if top <= anchor['cy'] <= bottom]
                group = [w for w in values if top <= (w['top'] + w['bottom']) / 2 <= bottom]
                tokens = _word_groups(group)
                if not row_ids:
                    if group:
                        return None
                    continue
                if len(tokens) != 1:
                    return None
                assignments[row_ids[0]] = tokens
                if len(row_ids) > 1:
                    batch_merges[row_ids[0]] = 'restart'
                    for index in row_ids[1:]:
                        batch_merges[index] = 'continue'
            if sum(len(line['words']) for group in assignments for line in group) != len(values):
                return None
            partitions.append(assignments)
            continue
        partition = _align_cells(_line_words(values), anchors)
        if partition is None:
            return None
        partitions.append(partition)
    result = []
    def append(cells, grid, boxes, top, bottom, ordinal, raw):
        ref = {'format': 'pdf', 'page': number, 'table': table, 'row': ordinal,
               'cells': [cell for cell, _ in cells], 'grid_cells': grid,
               'bbox': [xs[0], top, xs[-1], bottom], 'cell_bboxes': boxes,
               'bbox_units': 'pdf_points', 'text_mode': 'table',
               'extraction_method': 'pdfplumber', 'table_detection': 'segmented_horizontal_ruling',
               'layout_candidate': True, 'raw_cell_texts': raw}
        if batch_merges:
            ref['layout_notes'] = ['Batch span retained only within a local ruled band containing one literal batch token.']
        unit = row_unit(f'Page {number}, table {table}, row {ordinal}', ref, cells)
        unit['source_cells'] = []
        for cell, box, text in zip(grid, boxes, raw):
            selected = [w for w in inside if box[0] <= (w['x0'] + w['x1']) / 2 < box[2]
                        and box[1] - .5 <= (w['top'] + w['bottom']) / 2 <= box[3] + .5]
            lines = [{'text': line['text'], 'bbox': [min(w['x0'] for w in line['words']), line['top'],
                       max(w['x1'] for w in line['words']), line['bottom']]} for line in _line_words(selected)]
            unit['source_cells'].append({**cell, 'text': text, 'raw_text': text, 'bbox': box,
                                         'bbox_units': 'pdf_points', 'lines': lines})
        result.append((top + ordinal * .00001, unit))
    ordinal = 1
    if header:
        append(header[0], header[1], header[2], start['y'], header_end, ordinal, [text for _, text in header[0]])
        ordinal += 1
    for index, anchor in enumerate(anchors):
        cells, grid, boxes, raw = [], [], [], []
        all_words = []
        for col in range(len(columns)):
            lines = partitions[col][index]
            text = _cell_text(lines)
            cells.append((col + 1, text))
            grid.append({'column': col + 1, 'span': 1, 'vertical_merge': batch_merges.get(index, '') if col == 0 else ''})
            raw.append('\n'.join(line['text'] for line in lines))
            ws = [w for line in lines for w in line['words']]
            all_words.extend(ws)
            boxes.append([xs[col], min((w['top'] for w in ws), default=anchor['top']), xs[col + 1],
                          max((w['bottom'] for w in ws), default=anchor['bottom'])])
        top = min((w['top'] for w in all_words), default=anchor['top'])
        bottom = max((w['bottom'] for w in all_words), default=anchor['bottom'])
        append(cells, grid, boxes, top, bottom, ordinal, raw)
        ordinal += 1
    return {'bbox': [xs[0], start['y'], xs[-1], end['y']], 'detection': 'segmented_horizontal_ruling'}, result


def horizontal_tables(page, number, table_counter, row_unit, *, diagnostics=None):
    """Return isolated horizontal-rule tables, or leave candidates as body text."""
    words = page.extract_words(x_tolerance=2, y_tolerance=3)
    if not words or len(words) > 20000:
        return [], [], table_counter
    lines = _line_words(words)
    rules = _rulings(page, lines)
    starts = []
    for rule in rules:
        following = [line for line in lines if 0 <= line['top'] - rule['y'] <= 50
                     and any(rule['left'] <= (w['x0'] + w['x1']) / 2 <= rule['right'] for w in line['words'])]
        if not following or following[0]['top'] - rule['y'] > 16:
            continue
        next_rule = next((r for r in rules if r['y'] > rule['y'] + 3), None)
        header_lines = [line for line in following if next_rule is None or line['top'] < next_rule['y']]
        kind = _kind(' '.join(line['text'] for line in header_lines), following[0])
        if kind:
            starts.append((rule, kind))
    infos, units = [], []
    last_end = -1
    for pos, (start, kind) in enumerate(starts[:20]):
        if start['y'] < last_end:
            continue
        next_start = starts[pos + 1][0]['y'] if pos + 1 < len(starts) else page.height
        barriers = [line['top'] for line in lines if start['y'] + 18 < line['top'] < next_start and _BARRIER.match(line['text'])]
        limit = min([next_start, *barriers])
        candidates = [rule for rule in rules if start['y'] + 5 < rule['y'] < limit
                      and abs(rule['left'] - start['left']) <= 4 and abs(rule['right'] - start['right']) <= 4]
        if not candidates:
            if diagnostics is not None and len(diagnostics) < 200:
                diagnostics.append({'page': number, 'reason': 'horizontal_table_without_closed_local_bounds',
                                    'top': start['y'], 'action': 'native_body_fallback'})
            continue
        end = candidates[-1]
        candidate = _table(page, start, end, kind, rules, words, number, table_counter + 1, row_unit)
        if candidate is None:
            if diagnostics is not None and len(diagnostics) < 200:
                diagnostics.append({'page': number, 'reason': 'horizontal_table_alignment_unresolved',
                                    'bbox': [start['left'], start['y'], start['right'], end['y']],
                                    'action': 'native_body_fallback'})
            continue
        info, positioned = candidate
        table_counter += 1
        infos.append(info)
        units.extend(positioned)
        last_end = end['y']
    return infos, units, table_counter
