"""Local PDF text, table and image OCR extraction with page/cell provenance.

OCR candidates never constitute verified results. No remote OCR service is used.
"""
from __future__ import annotations

import csv
import io
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

PDF_BUILD = "pdf-2026-12-11.5"
PDF_TIME_BUDGET = 420
MAX_RENDER_PIXELS = 14_000_000
MAX_TABLES_PER_PAGE = 20


def _garbled(text):
    return (bool(re.search(r'\(cid:\d+\)', text))
            or text.count('\ufffd') > max(3, len(text) * .08)
            or sum(unicodedata.category(c) == 'Co' for c in text) > max(3, len(text) * .05))


def _lines(words):
    """Group actual word boxes, retaining visible horizontal gaps as tabs."""
    rows = []
    for word in sorted(words, key=lambda w: (w['top'] + w['height'] / 2, w['left'])):
        cy = word['top'] + word['height'] / 2
        match = next((r for r in reversed(rows[-4:])
                      if abs(r['cy'] - cy) <= max(3, min(r['height'], word['height']) * .5)), None)
        if match is None:
            rows.append({'cy': cy, 'height': word['height'], 'words': [word]})
        else:
            match['words'].append(word)
    output = []
    for row in rows:
        ws = sorted(row['words'], key=lambda w: w['left'])
        text = ''
        last = None
        for word in ws:
            if last:
                gap = word['left'] - last['left'] - last['width']
                text += '\t' if gap > max(word['height'], last['height']) * 1.6 else ' '
            text += word['text']
            last = word
        if text.strip():
            output.append({'text': text, 'top': min(w['top'] for w in ws), 'words': ws})
    return output


def _inside(word, box):
    x, y = word['left'] + word['width'] / 2, word['top'] + word['height'] / 2
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _source_cell(column, span, text, bbox, words, merge=''):
    """Keep line geometry outside the compact source reference.

    A multiline result must not be aligned to a criterion by splitting spaces.
    Original text and word-line boxes allow later parsers to prove alignment.
    """
    lines = []
    if bbox:
        for line in _lines([word for word in words if _inside(word, bbox)]):
            ws = line['words']
            lines.append({'text': line['text'], 'bbox': [min(w['left'] for w in ws),
                          min(w['top'] for w in ws), max(w['left'] + w['width'] for w in ws),
                          max(w['top'] + w['height'] for w in ws)]})
    return {'column': column, 'span': span, 'text': str(text or ''),
            'raw_text': str(text or ''), 'bbox': list(bbox) if bbox else None,
            'bbox_units': 'pdf_points', 'vertical_merge': merge, 'lines': lines}


def _bodies(words, tables, page, *, ocr=False, method='pdfplumber', rotation=0):
    outside = [w for w in words if not any(_inside(w, t['bbox']) for t in tables)]
    groups = {}
    for line in _lines(outside):
        # A table always splits surrounding body blocks; source order is retained.
        band = sum(line['top'] > table['bbox'][3] for table in tables)
        groups.setdefault(band, []).append(line)
    result = []
    for lines in groups.values():
        ref = {'format': 'pdf', 'page': page}
        if ocr:
            ref.update(text_mode='ocr', ocr=True, verification='ocr_unverified',
                       extraction_method=method, page_rotation_clockwise=rotation)
        text = '\n'.join(line['text'] for line in lines)
        result.append((lines[0]['top'], {'location': f'Page {page}', 'text': text, 'source_ref': ref}))
    return result


def _native_page(page, number, table_counter, row_unit, *, diagnostics=None):
    words = [{'text': w['text'], 'left': w['x0'], 'top': w['top'],
              'width': w['x1'] - w['x0'], 'height': w['bottom'] - w['top']}
             for w in page.extract_words()]
    if _garbled(' '.join(w['text'] for w in words)):
        raise ValueError('unreadable_native_glyphs')
    tables, result = [], []
    for table in page.find_tables()[:MAX_TABLES_PER_PAGE]:
        matrix = table.extract()
        if len(matrix) < 2 or max(map(len, matrix), default=0) < 2:
            continue
        table_counter += 1
        tables.append({'bbox': table.bbox})
        xs = sorted({round(x, 2) for cell in table.cells for x in (cell[0], cell[2])})
        ys = sorted({round(y, 2) for cell in table.cells for y in (cell[1], cell[3])})
        for r, (values, physical) in enumerate(zip(matrix, table.rows), 1):
            grid, cells, boxes, covered, source_cells = [], [], [], set(), []
            row_top = min(cell[1] for cell in physical.cells if cell)
            row_bottom = min((y for y in ys if y > row_top + .5), default=physical.bbox[3])
            for col, text in enumerate(values):
                if col in covered:
                    continue
                bbox = physical.cells[col] if col < len(physical.cells) else None
                span = 1
                if bbox and len(xs) >= 2:
                    lo = min(range(len(xs)), key=lambda x: abs(xs[x] - bbox[0]))
                    hi = min(range(len(xs)), key=lambda x: abs(xs[x] - bbox[2]))
                    span = max(1, hi - lo)
                covered.update(range(col + 1, col + span))
                merge = 'restart' if bbox and bbox[3] > row_bottom + .5 else ''
                if bbox is None and col + 1 < len(xs):
                    center_x = (xs[col] + xs[col + 1]) / 2
                    center_y = (row_top + row_bottom) / 2
                    if any(c[0] <= center_x < c[2] and c[1] < row_top - .5 and c[3] > center_y for c in table.cells):
                        merge = 'continue'
                grid.append({'column': col + 1, 'span': span, 'vertical_merge': merge})
                cells.append((col + 1, ' '.join(str(text or '').splitlines())))
                boxes.append(list(bbox) if bbox else None)
                source_cells.append(_source_cell(col + 1, span, text, bbox, words, merge))
            ref = {'format': 'pdf', 'page': number, 'table': table_counter, 'row': r,
                   'cells': [cell for cell, _ in cells], 'grid_cells': grid,
                   'bbox': list(physical.bbox), 'cell_bboxes': boxes,
                   'cell_line_counts': [len(str(v or '').splitlines()) for v in values],
                   'bbox_units': 'pdf_points', 'text_mode': 'table',
                   'extraction_method': 'pdfplumber'}
            unit = row_unit(f'Page {number}, table {table_counter}, row {r}', ref, cells)
            unit['source_cells'] = source_cells
            result.append((physical.bbox[1] + r * .0001, unit))
    if not tables:
        from pdf_ruled_layout import horizontal_tables
        table_infos, positioned, table_counter = horizontal_tables(page, number, table_counter, row_unit,
                                                                  diagnostics=diagnostics)
        tables.extend(table_infos)
        result.extend(positioned)
    result += _bodies(words, tables, number)
    return [u for _, u in sorted(result, key=lambda item: item[0])], table_counter


class TesseractOCR:
    def __init__(self):
        self.command = shutil.which('tesseract')
        self.available = bool(self.command)
        self.error = '' if self.available else 'tesseract_not_installed'
        self.languages = 'eng'
        if self.available:
            try:
                result = subprocess.run([self.command, '--list-langs'], capture_output=True,
                                        text=True, timeout=5)
                langs = set(result.stdout.splitlines())
                self.languages = '+'.join(x for x in ('eng', 'kor') if x in langs)
                self.available = bool(self.languages)
                self.error = '' if self.available else 'ocr_languages_unavailable'
            except (OSError, subprocess.TimeoutExpired):
                self.available = False
                self.error = 'ocr_engine_unavailable'

    def _data(self, path, timeout, *, psm=3):
        result = subprocess.run([self.command, str(path), 'stdout', '-l', self.languages,
                                 '--psm', str(psm), 'tsv'], capture_output=True, text=True,
                                timeout=max(.1, timeout), env={**os.environ, 'OMP_THREAD_LIMIT': '1'})
        if result.returncode:
            raise RuntimeError('ocr_engine_failed')
        words = []
        for row in csv.DictReader(io.StringIO(result.stdout), delimiter='\t'):
            if row.get('level') != '5' or not row.get('text', '').strip():
                continue
            try:
                words.append({'text': row['text'], 'left': float(row['left']),
                              'top': float(row['top']), 'width': float(row['width']),
                              'height': float(row['height']),
                              'confidence': max(0., min(1., float(row['conf']) / 100))})
            except (ValueError, KeyError):
                continue
        return words

    def recognize(self, image, timeout):
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix='vcc-ocr-') as td:
            path = Path(td) / 'page.png'
            image.save(path)
            rotation = 0
            try:
                osd = subprocess.run([self.command, str(path), 'stdout', '--psm', '0', '-l', 'osd'],
                                     capture_output=True, text=True, timeout=min(8, timeout))
                match = re.search(r'Rotate:\s*(0|90|180|270)\b', osd.stdout)
                if match:
                    rotation = int(match.group(1))
            except (OSError, subprocess.TimeoutExpired):
                pass
            if rotation:
                image = image.rotate(-rotation, expand=True)
                image.save(path)
            words = self._data(path, timeout - (time.monotonic() - started))
            # PSM 3 can read the prose yet omit every word inside a ruled
            # table. Supplement only such physically located empty tables.
            # The same upright image keeps both OCR passes in one coordinate
            # system; no primary word or source blank is rewritten.
            remaining = timeout - (time.monotonic() - started)
            cells = []
            if remaining > 3:
                try:
                    cells = _unread_raster_cells(image, words)
                    remaining = timeout - (time.monotonic() - started)
                    if cells and remaining > 3:
                        sparse = self._data(path, min(12., remaining), psm=11)
                        words = _supplement_table_words(words, sparse, cells)
                except (ImportError, OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
                    # A supplemental pass must not discard readable primary
                    # prose or turn it into a page-level OCR failure.
                    pass
            # Sparse layout can find a header while still skipping a data
            # row. Inspect only the initially unread physical cells that
            # remain empty and contain non-ruling ink. Crop coordinates are
            # translated back into this same upright page, never rescaled.
            cell_deadline = min(started + timeout, time.monotonic() + 12.)
            attempted = 0
            for cell in cells:
                if attempted >= 12 or cell_deadline - time.monotonic() < 1:
                    break
                if any(_inside(word, cell) for word in words):
                    continue
                crop = None
                try:
                    prepared = _glyph_cell_crop(image, cell)
                    if prepared is None:
                        continue
                    crop, (left, top) = prepared
                    crop_path = Path(td) / f'cell-{attempted}.png'
                    crop.save(crop_path)
                    if cell_deadline - time.monotonic() < 1:
                        break
                    attempted += 1
                    local = self._data(crop_path, min(3., cell_deadline - time.monotonic()), psm=6)
                    local = _supplement_table_words([], local, [[0, 0, crop.width, crop.height]],
                                                    recognition_pass='cell_psm6')
                    positioned = [{**word, 'left': word['left'] + left, 'top': word['top'] + top}
                                  for word in local]
                    words = _supplement_table_words(words, positioned, [cell], recognition_pass='cell_psm6')
                except (ImportError, OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
                    pass
                finally:
                    if crop is not None:
                        crop.close()
            return words, rotation

    def close(self):
        pass


def _unread_raster_cells(image, words):
    """Physical cell boxes only from ruled tables with no primary OCR text."""
    def row_unit(location, reference, cells):
        return {'source_ref': reference, 'text': ''}
    rows, tables, _ = _raster_table(image, words, 1, 0, row_unit, 'tesseract', 0)
    unread = {index for index, table in enumerate(tables, 1)
              if not any(_inside(word, table['bbox']) for word in words)}
    return [box for _, row in rows if row['source_ref']['table'] in unread
            for box in row['source_ref']['cell_bboxes']]


def _glyph_cell_crop(image, cell):
    """Return an inner cell crop only when non-border ink can be inspected."""
    import numpy as np
    left, top, right, bottom = cell
    inset = max(3, min(12, round(min(right - left, bottom - top) * .02)))
    bounds = (max(0, math.ceil(left + inset)), max(0, math.ceil(top + inset)),
              min(image.width, math.floor(right - inset)), min(image.height, math.floor(bottom - inset)))
    if bounds[2] - bounds[0] < 16 or bounds[3] - bounds[1] < 16:
        return None
    crop = image.crop(bounds)
    ink = np.asarray(crop.convert('L')) < 150
    # Residual straight borders are not evidence that a blank cell has text.
    horizontal = ink.sum(axis=1) > max(20, ink.shape[1] * .65)
    vertical = ink.sum(axis=0) > max(20, ink.shape[0] * .65)
    ink[horizontal, :] = False
    ink[:, vertical] = False
    ys, xs = np.nonzero(ink)
    if len(xs) < 20 or xs.max() - xs.min() < 2 or ys.max() - ys.min() < 2:
        crop.close()
        return None
    return crop, bounds[:2]


def _supplement_table_words(primary, sparse, cells, *, recognition_pass='sparse_table_psm11'):
    """Append nonoverlapping sparse words contained in a physical empty cell."""
    result = list(primary)
    for word in sparse:
        values = [word.get(key) for key in ('left', 'top', 'width', 'height')]
        if (not str(word.get('text', '')).strip() or
                not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values)):
            continue
        x, y, width, height = values
        if width <= 0 or height <= 0:
            continue
        right, bottom = x + width, y + height
        if not any(a - 1 <= x and b - 1 <= y and right <= c + 1 and bottom <= d + 1
                   for a, b, c, d in cells):
            continue
        overlap = False
        for existing in result:
            area = max(0., min(right, existing['left'] + existing['width']) - max(x, existing['left'])) * max(
                0., min(bottom, existing['top'] + existing['height']) - max(y, existing['top']))
            if area > min(width * height, existing['width'] * existing['height']) * .15:
                overlap = True
                break
        if not overlap:
            result.append({**word, 'recognition_pass': recognition_pass})
    return result


def _ocr_engine():
    engine = TesseractOCR()
    if engine.available:
        return engine, 'tesseract'
    if sys.platform == 'darwin':
        try:
            from pdf_macos_ocr import MacVisionOCR
            engine = MacVisionOCR()
            if engine.available:
                return engine, 'apple_vision'
        except (ImportError, OSError, RuntimeError):
            pass
    return engine, 'unavailable'


def _clusters(values, distance=4):
    groups = []
    for val in values:
        if groups and val - groups[-1][-1] <= distance:
            groups[-1].append(val)
        else:
            groups.append([val])
    return [round(sum(g) / len(g)) for g in groups]


def _ruling_mask(dark, *, vertical):
    """Keep continuous strokes longer than glyphs, rejecting text projections."""
    import numpy as np
    source = dark if vertical else dark.T
    length, count = source.shape
    minimum = max(35, int(length * .07))
    out = np.zeros_like(source)
    for col in range(count):
        vector = source[:, max(0, col - 1):min(count, col + 2)].any(axis=1)
        transitions = np.diff(np.r_[False, vector, False].astype('int8'))
        for start, end in zip(np.flatnonzero(transitions == 1), np.flatnonzero(transitions == -1)):
            if end - start >= minimum:
                out[start:end, col] = True
    return out if vertical else out.T


def _raster_table(image, words, number, table_counter, row_unit, method, rotation):
    """Only visible raster ruling supplies cell boundaries; never guess blank values."""
    import numpy as np
    # The full-size OCR boxes stay untouched; line detection alone is downscaled.
    scale = min(1., 2000 / max(image.size))
    small = image.convert('L').resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))))
    dark = np.asarray(small) < 150
    height, width = dark.shape
    vertical = _ruling_mask(dark, vertical=True)
    horizontal = _ruling_mask(dark, vertical=False)
    ys = _clusters(np.flatnonzero(horizontal.sum(axis=1) > width * .45).tolist())
    xs = _clusters(np.flatnonzero(vertical.sum(axis=0) > height * .12).tolist())
    if len(xs) < 3 or len(ys) < 3 or len(xs) > 40 or len(ys) > 100:
        return [], [], table_counter
    # Ignore isolated header/footer rules which do not reach the table's edges.
    valid_y = []
    for y in ys:
        if horizontal[max(0, y - 2):min(height, y + 3), max(0, xs[0] - 3):min(width, xs[-1] + 4)].sum(axis=0).mean() > 1:
            valid_y.append(y)
    ys = valid_y
    if len(ys) < 3:
        return [], [], table_counter
    # Independent ruled components on a page must never share a header. A gap
    # without both outer vertical borders ends a table; its text stays in body.
    components, current = [], []
    for top, bottom in zip(ys, ys[1:]):
        supports = []
        for x in (xs[0], xs[-1]):
            sample = vertical[top + 2:max(top + 3, bottom - 2), max(0, x - 2):min(width, x + 3)]
            supports.append(float(sample.any(axis=1).mean()) if sample.size else 0)
        if bottom - top >= 5 and min(supports) > .6:
            if not current:
                current = [top]
            current.append(bottom)
        elif current:
            if len(current) >= 3:
                components.append(current)
            current = []
    if len(current) >= 3:
        components.append(current)
    result, table_boxes = [], []
    for component in components:
        table_counter += 1
        table_box = [xs[0] / scale, component[0] / scale, xs[-1] / scale, component[-1] / scale]
        table_boxes.append({'bbox': table_box})
        result.extend(_raster_rows(vertical, words, xs, component, scale, number, table_counter,
                                   table_box, row_unit, method, rotation, raw_dark=dark))
    return result, table_boxes, table_counter


def _short_divider_supported(vertical, raw_dark, words, xs, ys, boundary, top, bottom, scale):
    """Recover a short header stroke rejected by the page-length line filter.

    The current row must contain real ink at the existing result-grid boundary,
    separate word boxes on both adjacent sides, and no word crossing that cut.
    At least two lower ruled bands must independently confirm the same physical
    separator. Text content and numeric patterns never supply a cut position.
    """
    if raw_dark is None or bottom - top < 8 or bottom - top > 80 * scale:
        return False
    import numpy as np
    height, width = raw_dark.shape
    x = xs[boundary]
    left, right = xs[boundary - 1] / scale, xs[boundary + 1] / scale
    box = [left, top / scale, right, bottom / scale]
    local = [word for word in words if _inside(word, box)]
    edge = x / scale
    margin = max(1., 2 / scale)
    if not local or any(word['left'] < edge + margin and word['left'] + word['width'] > edge - margin
                        for word in local):
        return False
    if not (any(word['left'] + word['width'] <= edge - margin for word in local)
            and any(word['left'] >= edge + margin for word in local)):
        return False
    sample = raw_dark[top + 2:max(top + 3, bottom - 2), max(0, x - 2):min(width, x + 3)]
    if not sample.size:
        return False
    ink = sample.any(axis=1)
    if float(ink.mean()) < .6:
        return False
    changes = np.diff(np.r_[False, ink, False].astype('int8'))
    longest = max((end - start for start, end in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1))), default=0)
    if longest < len(ink) * .5:
        return False
    confirmations = 0
    for a, b in zip(ys, ys[1:]):
        if a < bottom or b - a < 8:
            continue
        lower = vertical[a + 2:max(a + 3, b - 2), max(0, x - 2):min(width, x + 3)]
        if lower.size and float(lower.any(axis=1).mean()) > .85:
            confirmations += 1
            if confirmations >= 2:
                return True
    return False


def _raster_rows(dark, words, xs, ys, scale, number, table_counter, table_box, row_unit, method, rotation,
                 *, raw_dark=None):
    height, width = dark.shape
    result = []
    for rn, (top, bottom) in enumerate(zip(ys, ys[1:]), 1):
        if bottom - top < 5:
            continue
        cells, grids, boxes, confs, refinements = [], [], [], [], []
        col = 0
        while col < len(xs) - 1:
            end = col + 1
            while end < len(xs) - 1:
                x = xs[end]
                sample = dark[top + 2:max(top + 3, bottom - 2), max(0, x - 2):min(width, x + 3)]
                # A missing physical divider is a merged cell, not an empty column.
                if sample.size and (sample.any(axis=1)).mean() > .6:
                    break
                if _short_divider_supported(dark, raw_dark, words, xs, ys, end, top, bottom, scale):
                    refinements.append({'column_boundary': end + 1, 'x': x / scale,
                                        'evidence': 'short_raster_stroke_and_lower_grid'})
                    break
                end += 1
            box = [xs[col] / scale, top / scale, xs[end] / scale, bottom / scale]
            found = [w for w in words if _inside(w, box)]
            text = ' '.join(line['text'].replace('\t', ' ') for line in _lines(found))
            cells.append((col + 1, text))
            grids.append({'column': col + 1, 'span': end - col, 'vertical_merge': ''})
            boxes.append(box)
            confs.append(round(sum(w.get('confidence', 0) for w in found) / len(found), 3) if found else None)
            col = end
        ref = {'format': 'pdf', 'page': number, 'table': table_counter, 'row': rn,
               'cells': [c for c, _ in cells], 'grid_cells': grids, 'bbox': [table_box[0], top / scale, table_box[2], bottom / scale],
               'cell_bboxes': boxes, 'cell_ocr_confidence': confs, 'bbox_units': 'upright_image_pixels',
               'text_mode': 'ocr_table', 'ocr': True, 'verification': 'ocr_unverified',
               'extraction_method': method, 'table_detection': 'raster_ruling_candidate',
               'page_rotation_clockwise': rotation}
        if refinements:
            ref['column_refinement'] = refinements
        row_words = [w for w in words if _inside(w, ref['bbox'])]
        aligned_lines = _lines(row_words)
        # A border may enclose an entire specifications column. Retain physical
        # cell geometry but expose aligned lines as unverified row candidates,
        # rather than collapsing dozens of tests into one enormous text cell.
        split_lines = rn > 1 and len(aligned_lines) >= 4 and bottom - top > 80 * scale
        if split_lines:
            for line in aligned_lines:
                line_cells, line_confs = [], []
                for (column, _), box in zip(cells, boxes):
                    found = [w for w in line['words'] if _inside(w, box)]
                    line_cells.append((column, ' '.join(w['text'] for w in sorted(found, key=lambda w: w['left']))))
                    line_confs.append(round(sum(w.get('confidence', 0) for w in found) / len(found), 3) if found else None)
                line_ref = dict(ref, physical_row=rn, row_segmentation='ocr_line_alignment_candidate',
                                cell_ocr_confidence=line_confs)
                result.append((line['top'], row_unit(f'Page {number}, table {table_counter}', line_ref, line_cells)))
        else:
            result.append((top / scale, row_unit(f'Page {number}, table {table_counter}, row {rn}', ref, cells)))
    for number_in_table, (_, unit) in enumerate(result, 1):
        unit['source_ref']['row'] = number_in_table
        unit['location'] = f'Page {number}, table {table_counter}, row {number_in_table}'
    return result


def _render(document, page_index):
    page = document[page_index]
    try:
        width, height = page.get_size()
        scale = min(200 / 72, math.sqrt(MAX_RENDER_PIXELS / max(1, width * height)))
        bitmap = page.render(scale=scale)
        try:
            return bitmap.to_pil().copy()
        finally:
            bitmap.close()
    finally:
        page.close()


def extract_pdf(content, *, max_pages, max_chars, max_units, row_unit, pdf_layout=False,
                time_budget=PDF_TIME_BUDGET, engine_factory=None):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted:
        return [], {'status': 'encrypted'}, False
    total = len(reader.pages)
    meta = {'pdf_pages': total, 'processed_pages': [], 'textless_pages': [], 'ocr_pages': [],
            'unreadable_pages': [], 'ocr_unavailable_pages': [], 'ocr_failed_pages': [],
            'blank_pages': [], 'pending_pages': [], 'table_count': 0,
            'pdf_page_status': [], 'layout_unresolved_tables': [], 'extraction_version': PDF_BUILD,
            'figure_ocr_pages': [], 'figure_ocr_candidate_regions': [], 'figure_ocr_regions': [],
            'figure_ocr_failed_regions': [], 'figure_ocr_unavailable_regions': [],
            'figure_ocr_pending_regions': [], 'figure_ocr_skipped_regions': []}
    units, chars, truncated, table_counter = [], 0, total > max_pages, 0
    deadline = time.monotonic() + time_budget
    plumber = rendered = engine = None
    method = 'unavailable'
    try:
        try:
            import pdfplumber
            plumber = pdfplumber.open(io.BytesIO(content))
        except ImportError:
            meta['table_engine_unavailable'] = True
        for index in range(min(total, max_pages)):
            number = index + 1
            if time.monotonic() >= deadline - 3 or chars >= max_chars or len(units) >= max_units:
                truncated = True
                break
            native = reader.pages[index]
            page_units, page_method = [], 'text'
            try:
                text = (native.extract_text(extraction_mode='layout', layout_mode_space_vertically=False,
                                            layout_mode_strip_rotated=False) if pdf_layout else native.extract_text()) or ''
            except Exception:
                text = ''
            page = plumber.pages[index] if plumber else None
            images = page.images if page else list(native.images)
            image_area = sum(max(0, x.get('x1', 0) - x.get('x0', 0)) * max(0, x.get('bottom', 0) - x.get('top', 0))
                             for x in images if isinstance(x, dict))
            scanned = (not text.strip() and bool(images)) or (bool(page) and image_area > page.width * page.height * .45 and len(text.strip()) < 400)
            garbled = _garbled(text)
            if not text.strip():
                meta['textless_pages'].append(number)
            if not scanned and not garbled:
                if page:
                    try:
                        page_units, table_counter = _native_page(page, number, table_counter, row_unit,
                                                                 diagnostics=meta['layout_unresolved_tables'])
                    except Exception:
                        meta.setdefault('table_failed_pages', []).append(number)
                if not page_units and text.strip():
                    ref = {'format': 'pdf', 'page': number}
                    if pdf_layout:
                        ref['text_mode'] = 'layout'
                    page_units = [{'location': f'Page {number}', 'text': text, 'source_ref': ref}]
                if not text.strip() and not images:
                    meta['blank_pages'].append(number)
                    page_method = 'blank'
                if page and images:
                    # Native body/table evidence remains intact. Only large
                    # embedded diagrams with little native text get extra OCR.
                    regions = []
                    try:
                        from pdf_figure_ocr import figure_candidates, extract_figure_regions
                        regions, skipped = figure_candidates(page)
                        meta['figure_ocr_candidate_regions'].extend({'page': number, **region} for region in regions)
                        meta['figure_ocr_skipped_regions'].extend({'page': number, **region} for region in skipped)
                        if regions:
                            if (chars + sum(len(unit['text']) for unit in page_units) >= max_chars
                                    or len(units) + len(page_units) >= max_units):
                                meta['figure_ocr_pending_regions'].extend({'page': number, **region, 'reason': 'document_limit'} for region in regions)
                            elif time.monotonic() >= deadline - 3:
                                meta['figure_ocr_pending_regions'].extend({'page': number, **region, 'reason': 'time_budget'} for region in regions)
                            else:
                                if engine is None:
                                    engine, method = (engine_factory() if engine_factory else _ocr_engine())
                                image = None
                                try:
                                    if engine.available:
                                        if rendered is None:
                                            import pypdfium2
                                            rendered = pypdfium2.PdfDocument(content)
                                        image = _render(rendered, index)
                                    supplemental = extract_figure_regions(page, number, regions, image, engine,
                                                                         method, deadline, meta, _lines)
                                    page_units.extend(supplemental)
                                    if supplemental:
                                        page_method = 'native_with_figure_ocr'
                                finally:
                                    if image is not None:
                                        image.close()
                    except Exception:
                        meta['figure_ocr_failed_regions'].extend({'page': number, **region, 'reason': 'figure_pipeline_failed'} for region in regions)
                        if not regions:
                            meta['figure_ocr_failed_regions'].append({'page': number, 'reason': 'figure_candidate_failed'})
            else:
                try:
                    if engine is None:
                        engine, method = (engine_factory() if engine_factory else _ocr_engine())
                    if not engine.available:
                        meta['ocr_unavailable_pages'].append(number)
                        page_method = 'ocr_unavailable'
                    else:
                        if rendered is None:
                            import pypdfium2
                            rendered = pypdfium2.PdfDocument(content)
                        image = _render(rendered, index)
                        words, rotation = engine.recognize(image, timeout=max(.1, deadline - time.monotonic() - 2))
                        upright = image.rotate(-rotation, expand=True) if rotation else image
                        table_rows, boxes, table_counter = _raster_table(upright, words, number, table_counter, row_unit, method, rotation)
                        body = _bodies(words, boxes, number, ocr=True, method=method, rotation=rotation)
                        page_units = [u for _, u in sorted(table_rows + body, key=lambda x: x[0])]
                        if any(u['text'].strip() for u in page_units):
                            meta['ocr_pages'].append(number)
                            page_method = 'ocr'
                        else:
                            meta['ocr_failed_pages'].append(number)
                            page_method = 'ocr_empty'
                except (ImportError, OSError, RuntimeError, subprocess.TimeoutExpired, ValueError):
                    meta['ocr_failed_pages'].append(number)
                    page_method = 'ocr_failed'
                if not page_units and text.strip():
                    page_units = [{'location': f'Page {number}', 'text': text,
                                   'source_ref': {'format': 'pdf', 'page': number, 'text_mode': 'partial_native_text'}}]
                if number not in meta['ocr_pages']:
                    meta['unreadable_pages'].append(number)
            for unit in page_units:
                if pdf_layout and 'table' not in unit['source_ref'] and not unit['source_ref'].get('ocr'):
                    unit['source_ref'].setdefault('text_mode', 'layout')
                room = max_chars - chars
                if room <= 0 or len(units) >= max_units:
                    truncated = True
                    break
                if len(unit['text']) > room:
                    unit['text'] = unit['text'][:room]
                    unit.update(truncated=True, complete=False)
                    unit.pop('source_cells', None)
                    truncated = True
                units.append(unit)
                chars += len(unit['text'])
            meta['processed_pages'].append(number)
            meta['pdf_page_status'].append({'page': number, 'method': page_method,
                                            'status': 'unreadable' if number in meta['unreadable_pages'] else ('blank' if page_method == 'blank' else 'read')})
            if page:
                page.close()
            if truncated and (chars >= max_chars or len(units) >= max_units):
                break
        meta['pending_pages'] = list(range(len(meta['processed_pages']) + 1, total + 1))
        meta['table_count'] = table_counter
        meta['ocr_engine'] = method if meta['ocr_pages'] or meta['figure_ocr_pages'] else None
        meta['figure_ocr_engine'] = method if meta['figure_ocr_pages'] else None
        if engine is not None and hasattr(engine, 'initialization_seconds'):
            meta['figure_ocr_engine_initialization_seconds'] = engine.initialization_seconds
            if not engine.available and getattr(engine, 'error', ''):
                meta['figure_ocr_engine_error'] = engine.error
        if meta['pending_pages']:
            truncated = True
        return units, meta, truncated
    finally:
        if engine:
            engine.close()
        if rendered:
            rendered.close()
        if plumber:
            plumber.close()
