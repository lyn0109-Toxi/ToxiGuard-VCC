"""Supplement native PDF evidence with bounded, offline embedded-figure OCR.

Only large, sparsely text-covered embedded images are candidates. Native text
and tables are never replaced. OCR crop pixels and original PDF points remain
separate coordinate systems, and recognition never verifies a specification.
"""
from __future__ import annotations

import math
import re
import time

_NON_DIAGRAM_CAPTION = re.compile(r"\b(?:photograph|micrograph|microscopic|morphology|signature|signed\s+by)\b|서명", re.I)


def figure_candidates(page):
    words = page.extract_words()
    candidates, skipped, seen = [], [], set()
    area = max(1., page.width * page.height)
    for index, image in enumerate(page.images, 1):
        try:
            original = [float(image[key]) for key in ('x0', 'top', 'x1', 'bottom')]
        except (KeyError, TypeError, ValueError):
            continue
        if not all(math.isfinite(value) for value in original):
            continue
        bbox = [max(0., original[0]), max(0., original[1]), min(page.width, original[2]), min(page.height, original[3])]
        width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if width < 150 or height < 100 or width * height / area < .08 or image.get('imagemask'):
            continue
        identity = tuple(round(value, 2) for value in bbox)
        if identity in seen:
            continue
        seen.add(identity)
        region = {'figure': index, 'bbox': bbox, 'area_fraction': round(width * height / area, 5)}
        overlap = [word for word in words if bbox[0] <= (word['x0'] + word['x1']) / 2 <= bbox[2]
                   and bbox[1] <= (word['top'] + word['bottom']) / 2 <= bbox[3]]
        region['native_characters_inside'] = sum(len(word['text'].strip()) for word in overlap)
        if region['native_characters_inside'] > 80:
            skipped.append({**region, 'reason': 'figure_text_already_native'})
            continue
        caption = ' '.join(word['text'] for word in words
                           if bbox[0] - 20 <= (word['x0'] + word['x1']) / 2 <= bbox[2] + 20
                           and bbox[3] <= word['top'] <= bbox[3] + 42)
        if _NON_DIAGRAM_CAPTION.search(caption):
            skipped.append({**region, 'reason': 'photograph_or_signature_caption'})
            continue
        candidates.append(region)
    return candidates, skipped


def crop_figure(image, region, page_size):
    width, height = page_size
    x0, y0, x1, y1 = region['bbox']
    crop = [max(0, math.floor(x0 * image.width / width)), max(0, math.floor(y0 * image.height / height)),
            min(image.width, math.ceil(x1 * image.width / width)), min(image.height, math.ceil(y1 * image.height / height))]
    if crop[2] <= crop[0] or crop[3] <= crop[1]:
        raise ValueError('Empty figure crop')
    return image.crop(crop), crop


def _diagram_like(image):
    """Reject blank/continuous-tone photographs before invoking OCR."""
    import numpy as np
    sample = image.convert('RGB')
    sample.thumbnail((500, 500))
    pixels = np.asarray(sample)
    light = float((pixels.min(axis=2) > 235).mean())
    dark = float((pixels.max(axis=2) < 80).mean())
    if light > .998:
        return False, 'blank_figure'
    if light < .35 or dark > .48:
        return False, 'continuous_tone_photo'
    if dark < .0003:
        # Rasterised source tables can use grey type with no near-black ink.
        # Treat only sparse, visibly contrasting marks on mostly white paper
        # as that exception; continuous-tone/large shaded regions keep the
        # photo and blank guards instead of sending every pale image to OCR.
        grey_ink = float((pixels.max(axis=2) < 220).mean())
        if light < .65 or not .0003 <= grey_ink <= .20:
            return False, 'blank_figure'
    return True, ''


def _figure_unit(words, rotation, region, page_number, method, crop_box, page_image_size, page_size, lines):
    if rotation not in (0, 90, 180, 270) or not isinstance(words, list):
        raise ValueError('Invalid figure OCR response')
    width, height = crop_box[2] - crop_box[0], crop_box[3] - crop_box[1]
    upright_size = [height, width] if rotation in (90, 270) else [width, height]
    clean = []
    for word in words:
        if not isinstance(word, dict) or not isinstance(word.get('text'), str):
            raise ValueError('Invalid figure OCR word')
        values = [word.get(key) for key in ('left', 'top', 'width', 'height')]
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in values):
            raise ValueError('Invalid figure OCR word geometry')
        left, top, w, h = values
        if not (left >= 0 and top >= 0 and w > 0 and h > 0
                and left + w <= upright_size[0] + .1 and top + h <= upright_size[1] + .1):
            raise ValueError('Figure OCR word outside corrected crop')
        if word['text'].strip():
            clean.append(word)
    text = '\n'.join(line['text'].replace('\t', ' ') for line in lines(clean))
    if len(clean) < 2 or len(re.sub(r'\s+', '', text)) < 8:
        return None
    # A name-only single-line image is commonly a signature, not a flow/chart.
    if len(text.splitlines()) < 2 and not re.search(r'\d', text):
        return None
    confidences = [word['confidence'] for word in clean if isinstance(word.get('confidence'), (int, float))
                   and math.isfinite(word['confidence']) and 0 <= word['confidence'] <= 1]
    reference = {'format': 'pdf', 'page': page_number, 'figure': region['figure'],
                 'bbox': list(region['bbox']), 'bbox_units': 'pdf_points',
                 'figure_bbox': list(region['bbox']), 'figure_bbox_units': 'pdf_points',
                 'crop_bbox': crop_box, 'crop_bbox_units': 'rendered_page_pixels',
                 'rendered_page_size': list(page_image_size), 'pdf_page_size': list(page_size),
                 'ocr_image_size': upright_size, 'ocr_bbox_units': 'upright_crop_image_pixels',
                 'ocr_rotation_clockwise': rotation,
                 'ocr_words': [{key: word[key] for key in ('text', 'left', 'top', 'width', 'height', 'confidence') if key in word} for word in clean],
                 'text_mode': 'ocr_figure', 'ocr': True, 'verification': 'ocr_unverified',
                 'extraction_method': method, 'content_scope': 'embedded_figure',
                 'evidence_role': 'supplemental_figure_text', 'approved_specification_inferred': False}
    if confidences:
        reference['ocr_confidence'] = round(sum(confidences) / len(confidences), 3)
    return {'location': f'Page {page_number}, figure {region["figure"]}', 'text': text,
            'source_ref': reference}


def extract_figure_regions(page, number, regions, image, engine, method, deadline, meta, lines):
    """Return supplemental units; each region has an explicit success/failure."""
    result = []
    for region in regions:
        state = {'page': number, **region}
        if time.monotonic() >= deadline - 3:
            meta['figure_ocr_pending_regions'].append({**state, 'reason': 'time_budget'})
            continue
        if not engine.available:
            meta['figure_ocr_unavailable_regions'].append({**state, 'reason': 'ocr_engine_unavailable'})
            continue
        cropped = None
        try:
            cropped, crop_box = crop_figure(image, region, (page.width, page.height))
            suitable, reason = _diagram_like(cropped)
            if not suitable:
                meta['figure_ocr_skipped_regions'].append({**state, 'reason': reason})
                continue
            words, rotation = engine.recognize(cropped, timeout=max(.1, min(45., deadline - time.monotonic() - 2)))
            unit = _figure_unit(words, rotation, region, number, method, crop_box,
                                image.size, (page.width, page.height), lines)
            if unit is None:
                meta['figure_ocr_failed_regions'].append({**state, 'reason': 'no_usable_figure_text'})
                continue
            result.append(unit)
            meta['figure_ocr_regions'].append({**state, 'status': 'read', 'characters': len(unit['text']),
                                               'rotation_clockwise': rotation})
            if number not in meta['figure_ocr_pages']:
                meta['figure_ocr_pages'].append(number)
        except Exception:
            # Supplemental failure must not discard this page's native units.
            meta['figure_ocr_failed_regions'].append({**state, 'reason': 'figure_ocr_failed'})
        finally:
            if cropped is not None:
                cropped.close()
    return result
