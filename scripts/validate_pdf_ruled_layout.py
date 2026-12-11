"""Synthetic horizontal-only Word-export table regressions; no private data."""
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
import pdfplumber
from document_insights import _row_unit
from pdf_extraction import _bodies
from pdf_ruled_layout import horizontal_tables
from ctd_review import build_ctd_review
from ctd_metrics import extract_ctd_metrics
from ctd_quality_insights import extract_quality_insights


def pdf(tables, extra=()):
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    commands = []
    for bounds, rules, words in tables:
        for top, segments in rules:
            for left, right in segments:
                commands.append(f'{left} {800-top} {right-left} 0.5 re f')
        for text, x, top in words:
            text = text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            commands.append(f'BT /F1 10 Tf {x} {800-top-10} Td ({text}) Tj ET')
    for text, x, top in extra:
        commands.append(f'BT /F1 10 Tf {x} {800-top-10} Td ({text}) Tj ET')
    stream = DecodedStreamObject(); stream.set_data('\n'.join(commands).encode())
    page[NameObject('/Contents')] = writer._add_object(stream)
    result = io.BytesIO(); writer.write(result)
    return result.getvalue()


def spec(top=100, *, crossed=False):
    segments = [(40, 169.5), (170, 399.5), (400, 550)]
    rules = [(top, segments), (top+30, segments), (top+150, segments)]
    words = [('Test', 70, top+10), ('Acceptance criteria', 220, top+10), ('Method', 450, top+10),
             ('Water', 70, top+50), ('NMT 1%', 220, top+50), ('KF', 450, top+50),
             ('Assay', 70, top+100), ('95-105%', 220, top+100), ('LC', 450, top+100)]
    if crossed:
        words[-2] = ('95-105%', 390, top+100)
    return ([40, top, 550, top+150], rules, words)


def time_table(top, endpoint, batch):
    segments = [(40, 209.5), (210, 379.5), (380, 550)]
    rules = [(top, segments), (top+30, segments), (top+100, segments)]
    words = [('Batch', 70, top+10), ('Initial', 250, top+10), (endpoint, 450, top+10),
             (batch, 70, top+60), ('99%', 250, top+60)]
    return ([40, top, 550, top+100], rules, words)


def extract(content, *, diagnostics=None):
    with pdfplumber.open(io.BytesIO(content)) as doc:
        page = doc.pages[0]
        assert not page.find_tables(), 'Fixture must exercise horizontal-only fallback'
        infos, rows, count = horizontal_tables(page, 1, 0, _row_unit, diagnostics=diagnostics)
        words = [{'text': w['text'], 'left': w['x0'], 'top': w['top'], 'width': w['x1']-w['x0'], 'height': w['bottom']-w['top']}
                 for w in page.extract_words()]
        body = _bodies(words, infos, 1)
    return infos, rows, body, count


class HorizontalLayoutChecks(unittest.TestCase):
    def test_horizontal_only_specifications_reach_quality_controls(self):
        infos, rows, body, count = extract(pdf([spec()], [('3.2.P.5.1 Specifications', 40, 50)]))
        self.assertEqual(count, 1)
        self.assertEqual([u['text'] for _, u in rows], ['Test\tAcceptance criteria\tMethod', 'Water\tNMT 1%\tKF', 'Assay\t95-105%\tLC'])
        units = [u for _, u in sorted(rows+body, key=lambda item:item[0])]
        report = build_ctd_review([{'file_id':'fixture', 'name':'fixture.pdf','result':{'status':'ok','units':units}}])
        controls = extract_quality_insights(report, extract_ctd_metrics(report['sections']))['controls']
        self.assertEqual([r['test'] for r in controls], ['Water', 'Assay'])
        self.assertTrue(all(r['evidence_status']=='criterion_only' for r in controls))

    def test_separate_tables_keep_distinct_endpoints_and_between_text(self):
        infos, rows, body, count = extract(pdf([time_table(100,'6M','A01'),time_table(350,'12M','B01')], [('Narrative between separate tables',40,270)]))
        self.assertEqual(count, 2)
        self.assertLess(infos[0]['bbox'][3], infos[1]['bbox'][1])
        self.assertIn('Narrative between separate tables','\n'.join(u['text'] for _,u in body))
        units=[u for _,u in sorted(rows+body,key=lambda item:item[0])]
        report=build_ctd_review([{'file_id':'fixture','name':'fixture.pdf','result':{'status':'ok','units':units}}])
        records=extract_ctd_metrics(report['sections'])
        self.assertEqual([(r['batch'],r['timepoint'],r['result']) for r in records], [('A01','Initial','99%'),('A01','6M',''),('B01','Initial','99%'),('B01','12M','')])
        self.assertTrue(all(r['value'] is None for r in records if r['result']==''))

    def test_multiple_criteria_lines_stay_with_their_centred_test(self):
        bounds, rules, _ = spec()
        words=[('Test',70,110),('Acceptance criteria',220,110),('Method',450,110),
               ('Assay',70,150),('95-105%',220,150),('LC',450,150),
               ('Impurities',70,200),('A: NMT 1%',220,185),('B: NMT 2%',220,200),('Total: NMT 3%',220,215),('LC',450,200)]
        _, rows, _, count = extract(pdf([(bounds,rules,words)]))
        self.assertEqual(count,1)
        self.assertEqual(rows[1][1]['text'],'Assay\t95-105%\tLC')
        self.assertEqual(rows[2][1]['text'],'Impurities\tA: NMT 1% B: NMT 2% Total: NMT 3%\tLC')

    def test_a_word_crossing_a_column_cut_keeps_the_entire_table_as_body(self):
        diagnostics=[]
        infos, rows, body, count = extract(pdf([spec(crossed=True)]), diagnostics=diagnostics)
        self.assertEqual((infos,rows,count),([],[],0))
        self.assertIn('95-105%','\n'.join(u['text'] for _,u in body))
        self.assertEqual(diagnostics[0]['reason'],'horizontal_table_alignment_unresolved')
        self.assertEqual(diagnostics[0]['action'],'native_body_fallback')

    def test_incompatible_row_alignment_is_not_silently_cropped(self):
        bounds,rules,words=spec()
        words.append(('Unassignable cell note',220,225))
        infos,rows,body,count=extract(pdf([(bounds,rules,words)]))
        self.assertEqual((infos,rows,count),([],[],0))
        self.assertIn('Unassignable cell note','\n'.join(u['text'] for _,u in body))


if __name__=='__main__':unittest.main(verbosity=2)
