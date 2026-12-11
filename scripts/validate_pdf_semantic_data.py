"""Common PDF integration, literal cells, safe graph breaks and UI selection."""
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject
from document_insights import analyse_units, _extract
from document_data_inventory import build_document_inventory
from pdf_semantic_data import build_pdf_semantic_data, merge_pdf_quality, dissolution_plot_rows, dissolution_axis_domains, dissolution_datasets
from pdf_semantic_data_ui import structured_frame
from ctd_test_catalog import build_test_catalog
from validate_pdf_extraction import native_pdf
import validate_pdf_semantic_dissolution as dissolution_fixture
paired = dissolution_fixture.paired


def record(table, ident='fixture-doc'):
    page = table['units'][0]['source_ref']['page']
    caption = {'text': table.get('caption', ''), 'location': f'Page {page}', 'source_ref': {'format': 'pdf', 'page': page}}
    return {'file_id': ident, 'name': 'Synthetic.pdf', 'result': {'status': 'ok', 'units': [caption, *deepcopy(table['units'])]}}


class SemanticIntegrationChecks(unittest.TestCase):
    def test_native_multiline_geometry_survives_the_real_document_pipeline(self):
        reader = PdfReader(io.BytesIO(native_pdf()))
        writer = PdfWriter(); writer.add_page(reader.pages[0]); page = writer.pages[0]
        raw = page.get_contents().get_data() + b'\nBT /F1 12 Tf 220 608 Td (continued) Tj ET'
        stream = DecodedStreamObject(); stream.set_data(raw); page[NameObject('/Contents')] = writer._add_object(stream)
        out = io.BytesIO(); writer.write(out)
        result = _extract('Synthetic.pdf', out.getvalue())
        unit = next(u for u in result['units'] if u.get('source_ref', {}).get('row') == 2)
        cell = unit['source_cells'][1]
        self.assertEqual(cell['raw_text'], '99.2%\ncontinued')
        self.assertEqual([line['text'] for line in cell['lines']], ['99.2%', 'continued'])
        self.assertEqual(cell['bbox_units'], 'pdf_points')
        self.assertNotIn('source_cells', unit['source_ref'])
        self.assertEqual(unit['text'].split('\t')[1], '99.2% continued')

    def test_capped_unit_is_explicit_and_does_not_export_uncapped_cell_text(self):
        r = record(paired()); unit = r['result']['units'][1]
        before = deepcopy(unit)
        with patch('document_insights.MAX_CHARS', 8):
            result = analyse_units([unit])
        self.assertTrue(result['units'][0]['truncated'])
        self.assertFalse(result['units'][0]['complete'])
        self.assertNotIn('source_cells', result['units'][0])
        self.assertEqual(unit, before)

    def test_inventory_automatically_structures_slots_without_mutating_source(self):
        r = record(paired()); before = deepcopy(r); data = build_document_inventory([r])
        self.assertEqual(r, before)
        semantic = data['structured_data']
        self.assertEqual(semantic['coverage']['dissolution_slots'], 6)
        self.assertEqual(semantic['coverage']['blank_dissolution_slots'], 1)
        self.assertEqual(data['coverage']['source_units'], data['coverage']['accounted_units'])
        self.assertEqual([p['value_raw'] for p in semantic['facts'][:6]], ['0', '97.0', '98.0', '0', '', '99.0'])
        self.assertFalse(semantic['coverage']['all_source_content_structured'])

    def test_non_pdf_tables_are_not_relabelled_or_fed_to_pdf_parsers(self):
        r = record(paired())
        for u in r['result']['units']: u['source_ref']['format'] = 'docx'
        data = build_document_inventory([r])
        self.assertEqual(data['structured_data']['facts'], [])
        self.assertEqual(data['coverage']['source_units'], 4)

    def test_plot_breaks_at_internal_blank_and_retains_zero_and_document_namespace(self):
        data = build_document_inventory([record(paired()), record(paired(), 'other-doc')])
        points = data['structured_data']['dissolution']['dissolution_points']
        rows = dissolution_plot_rows(points)
        self.assertEqual(len(rows), 10)
        self.assertEqual(sum(r['value'] == 0 for r in rows), 4)
        formula = [r for r in rows if r['series'] == 'Formula A']
        self.assertEqual(len({r['segment'] for r in formula}), 4)
        self.assertFalse(any(r['time'] == 5 for r in formula))

    def test_leaf_quality_replaces_only_matching_batches_and_keeps_original_groups(self):
        source = dissolution_fixture.SemanticDissolutionChecks().quality_table()
        data = build_document_inventory([record(source)])
        originals = []
        for row_no, test in [(3, 'Description'), (4, 'Dissolution'), (5, 'Assay')]:
            for batch in ('DEV-1', 'REF-2'):
                unit = source['units'][row_no-1]
                originals.append({'id': f'{test}-{batch}', 'test': test, 'criterion': 'source compound criterion',
                                  'result': 'source compound result', 'entity': 'product', 'batch': batch,
                                  'document_id': 'fixture-doc', 'document_name': 'Synthetic.pdf',
                                  'source_ref': deepcopy(unit['source_ref']), 'location': unit['location'],
                                  'source_verification': 'native_source_unconfirmed',
                                  'source_scope_note': 'Development comparison; no release decision',
                                  'record_scope': 'development_batch_comparison'})
        quality = {'controls': originals}; before = deepcopy(quality)
        merged = merge_pdf_quality(quality, data)
        self.assertEqual(quality, before)
        self.assertEqual(len(merged['controls']), 10)
        self.assertEqual(len(merged['compound_source_controls']), 4)
        catalog = build_test_catalog(merged['controls'])
        self.assertEqual(len(catalog), 5)
        self.assertTrue(all(len(entry['records']) == 2 for entry in catalog))
        self.assertTrue(all(r.get('comparison', 'unassessed') == 'unassessed' for r in merged['controls']))
        self.assertTrue(all(r['source_verification'] == 'native_source_unconfirmed' for r in merged['controls']))
        self.assertTrue(all('no release decision' in r['source_scope_note'] for r in merged['controls']))
        other = deepcopy(quality); other['controls'][0]['batch'] = 'OTHER'
        held = merge_pdf_quality(other, data)
        self.assertEqual(held['controls'][:2], other['controls'][:2])

    def test_axes_keep_blank_tail_time_and_common_range_without_creating_points(self):
        data = build_document_inventory([record(paired())])
        points = deepcopy(data['structured_data']['dissolution']['dissolution_points'])
        blank = deepcopy(points[-1]); blank.update(id='tail-blank', time='180', raw='', numeric_value=None)
        points.append(blank)
        axes = dissolution_axis_domains(points)
        self.assertEqual(axes['time'], [0., 180.])
        self.assertEqual(axes['value'][0], 0.)
        self.assertGreater(axes['value'][1], 99.)
        self.assertFalse(any(r['time'] == 180 for r in dissolution_plot_rows(points)))

    def test_search_selects_table_without_removing_blank_gaps_or_other_series(self):
        points = build_document_inventory([record(paired()),record(paired(),'other-doc')])['structured_data']['dissolution']['dissolution_points']
        selected = {p['id'] for p in points if p['document_id']=='fixture-doc' and p['series']=='Formula A' and p['raw']!=''}
        datasets = dissolution_datasets(points, selected)
        self.assertEqual(len(datasets), 1)
        full = next(iter(datasets.values()))
        self.assertEqual(len(full), 6); self.assertEqual(sum(p['raw']=='' for p in full), 1)
        formula = [r for r in dissolution_plot_rows(full) if r['series']=='Formula A']
        self.assertEqual(len({r['segment'] for r in formula}), 2)
        self.assertEqual({p['document_id'] for p in full}, {'fixture-doc'})

    def test_display_preserves_parser_verification_holds(self):
        facts = deepcopy(build_document_inventory([record(paired())])['structured_data']['facts'][:3])
        for f in facts: f.pop('verification_required', None)
        facts[0].update(source_verification='layout_alignment_candidate',verification_required=True)
        facts[1]['verification'] = {'status':'ocr_unverified', 'required':True}
        facts[2]['verification_required'] = True
        frame = structured_frame(facts)
        self.assertEqual(frame['확인 상태'].tolist(), ['구조 확인 필요', '인식값 대조', '근거 확인 필요'])

    def test_structured_ui_graph_and_cell_detail_do_not_expose_raw_paragraphs(self):
        data = build_document_inventory([record(paired())])
        page = AppTest.from_string('''
import streamlit as st
from pdf_semantic_data_ui import render
render(st.session_state['data'],st.session_state['data']['structured_data']['facts'],prefix='qa_fields')
''', default_timeout=30)
        page.session_state['data'] = data; page.run()
        self.assertFalse(page.exception, [e.message for e in page.exception])
        frame = page.dataframe[0]
        page.session_state[frame.key] = {'selection': {'cells': [[4, '추출값']]}}
        page.run(); self.assertFalse(page.exception, [e.message for e in page.exception])
        self.assertEqual(page.session_state['qa_fields_selected_id'], data['structured_data']['facts'][4]['id'])
        self.assertTrue(any('원문 빈칸' in e.proto.body for e in page.get('html')))
        self.assertTrue(all(not e.proto.expanded for e in page.expander))
        page.session_state['data'] = build_document_inventory([record(paired(), 'new-doc')]); page.run()
        self.assertFalse(page.exception)
        self.assertIsNone(page.session_state['qa_fields_selected_id'])


if __name__ == '__main__': unittest.main(verbosity=2)
