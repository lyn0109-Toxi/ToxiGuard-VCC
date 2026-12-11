"""PDF body/table/OCR regressions using synthetic local documents only."""
import io
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject
from PIL import Image, ImageDraw
from document_insights import _extract, _row_unit
from pdf_extraction import extract_pdf, _raster_table, _bodies, _garbled
from ctd_review import build_ctd_review


def native_pdf(*, pages=1):
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=600, height=800)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
        commands = ['BT /F1 12 Tf 40 750 Td (Product name: Fixture tablet) Tj ET',
                    'BT /F1 12 Tf 40 725 Td (3.2.P.8 Stability) Tj ET']
        for x in [40, 210, 380, 550]:commands.append(f'{x} 540 m {x} 680 l S')
        for y in [540, 575, 610, 645, 680]:commands.append(f'40 {y} m 550 {y} l S')
        rows = [('Batch', 'Initial', '12M'), ('A01', '99.2%', ''), ('A02', '0', '-'), ('A03', '98.5%', '97.9%')]
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                if text:commands.append(f'BT /F1 12 Tf {50 + 170*c} {658 - 35*r} Td ({text}) Tj ET')
        stream = DecodedStreamObject();stream.set_data('\n'.join(commands).encode())
        page[NameObject('/Contents')] = writer._add_object(stream)
    out = io.BytesIO();writer.write(out);return out.getvalue()


def image_pdf():
    image = Image.new('RGB', (900, 600), 'white')
    draw = ImageDraw.Draw(image)
    draw.text((80, 60), 'STABILITY REPORT Fixture tablet', fill='black')
    for x in [60, 320, 580, 840]:draw.line((x, 160, x, 500), fill='black', width=2)
    for y in [160, 245, 330, 415, 500]:draw.line((60, y, 840, y), fill='black', width=2)
    writer = PdfWriter();page = writer.add_blank_page(width=900, height=600)
    obj = DecodedStreamObject();obj.set_data(image.tobytes())
    obj.update({NameObject('/Type'):NameObject('/XObject'),NameObject('/Subtype'):NameObject('/Image'),
                NameObject('/Width'):NumberObject(900),NameObject('/Height'):NumberObject(600),
                NameObject('/ColorSpace'):NameObject('/DeviceRGB'),NameObject('/BitsPerComponent'):NumberObject(8)})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/XObject'):DictionaryObject({NameObject('/Scan'):writer._add_object(obj)})})
    stream=DecodedStreamObject();stream.set_data(b'q 900 0 0 600 0 0 cm /Scan Do Q')
    page[NameObject('/Contents')]=writer._add_object(stream)
    out=io.BytesIO();writer.write(out);return out.getvalue()


def run_pdf(content, **kwargs):
    return extract_pdf(content,max_pages=kwargs.pop('max_pages',120),max_chars=300000,max_units=2000,
                       row_unit=_row_unit,**kwargs)


class FakeOCR:
    available=True
    def __init__(self):self.closed=False
    def recognize(self,image,timeout):
        scale=image.width/900
        def word(text,left,top,width=90):return dict(text=text,left=left*scale,top=top*scale,width=width*scale,height=20*scale,confidence=.97)
        return [word('Product name: Fixture tablet',80,70,320),
                word('Batch',80,190),word('Initial',340,190),word('12M',600,190),
                word('A01',80,275),word('99.2%',340,275),
                word('A02',80,360),word('0',340,360),word('-',600,360),
                word('A03',80,445),word('98.5%',340,445),word('97.9%',600,445)],0
    def close(self):self.closed=True


class PDFTests(unittest.TestCase):
    def test_unreadable_font_encodings_trigger_fallback(self):
        self.assertTrue(_garbled('(cid:123) (cid:124)'))
        self.assertTrue(_garbled('\ue001'*15))
        self.assertFalse(_garbled('Assay 99.2% at 25°C'))

    def test_native_vertical_merge_is_explicit_geometry(self):
        writer=PdfWriter();page=writer.add_blank_page(600,800)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
        commands=[]
        for x in [40,160,260,380,550]:commands.append(f'{x} 575 m {x} 680 l S')
        for y in [575,645,680]:commands.append(f'40 {y} m 550 {y} l S')
        commands.append('160 610 m 550 610 l S')
        for text,x,y in [('Batch',50,660),('Item',170,660),('Initial',270,660),('12M',390,660),('A01',50,625),('AS',170,625),('99%',270,625),('98%',390,625),('S',170,590),('97%',270,590),('96%',390,590)]:commands.append(f'BT /F1 12 Tf {x} {y} Td ({text}) Tj ET')
        stream=DecodedStreamObject();stream.set_data('\n'.join(commands).encode());page[NameObject('/Contents')]=writer._add_object(stream)
        out=io.BytesIO();writer.write(out)
        units,_,_=run_pdf(out.getvalue());rows=[u for u in units if 'table' in u['source_ref']]
        self.assertEqual(rows[1]['source_ref']['grid_cells'][0]['vertical_merge'],'restart')
        self.assertEqual(rows[2]['source_ref']['grid_cells'][0]['vertical_merge'],'continue')
        self.assertEqual(rows[2]['text'],'\tS\t97%\t96%')
    def test_disconnected_scan_tables_never_share_headers_or_capture_between_text(self):
        image=Image.new('RGB',(900,1000),'white');draw=ImageDraw.Draw(image)
        words=[]
        for top,header,batch in [(100,'6M','A'),(600,'12M','B')]:
            for x in [60,320,580,840]:draw.line((x,top,x,top+300),fill='black',width=2)
            for y in [top,top+100,top+200,top+300]:draw.line((60,y,840,y),fill='black',width=2)
            for text,left,y in [('Batch',80,top+30),('Initial',340,top+30),(header,600,top+30),(batch,80,top+130),('99%',340,top+130),('98%',600,top+130)]:
                words.append(dict(text=text,left=left,top=y,width=70,height=20,confidence=.95))
        words.append(dict(text='Between tables',left=80,top=470,width=220,height=20,confidence=.95))
        rows,boxes,count=_raster_table(image,words,1,0,_row_unit,'fixture',0)
        self.assertEqual(count,2);self.assertEqual(len(boxes),2)
        self.assertEqual({r['source_ref']['table'] for _,r in rows},{1,2})
        self.assertNotIn('Between tables','\n'.join(r['text'] for _,r in rows))
        body=_bodies(words,boxes,1,ocr=True,method='fixture')
        self.assertIn('Between tables','\n'.join(r['text'] for _,r in body))

    def _short_header_fixture(self, *, stroke=True, crossing=False, lower_rows=3):
        image=Image.new('RGB',(900,1000),'white');draw=ImageDraw.Draw(image)
        ys=[100,130,220]+[220+(200 if lower_rows==1 else 100)*i for i in range(1,lower_rows+1)]
        for x in [60,320,840]:draw.line((x,100,x,ys[-1]),fill='black',width=2)
        # The header divider is shorter than the page-length ruling filter.
        # The gap below it is a genuine merged cell and must stay merged.
        if stroke:draw.line((580,100,580,130),fill='black',width=2)
        draw.line((580,220,580,ys[-1]),fill='black',width=2)
        for y in ys:draw.line((60,y,840,y),fill='black',width=2)
        words=[dict(text=text,left=x,top=y,width=w,height=14,confidence=.95)
               for text,x,y,w in [('Batch',80,106,70),('Initial',340,106,70),('12M',600,106,70),
                                  ('Specifications',340,160,200),('A01',80,250,70),
                                  ('99.2%',340,250,70),('98.1%',600,250,70)]]
        if crossing:
            words=[word for word in words if word['text'] not in {'Initial','12M'}]
            words.append(dict(text='Combined heading',left=510,top=106,width=160,height=14,confidence=.95))
        return _raster_table(image,words,1,0,_row_unit,'fixture',0)[0]

    def test_short_header_rule_uses_word_boxes_and_lower_grid(self):
        rows=[unit for _,unit in self._short_header_fixture()]
        self.assertEqual(rows[0]['text'],'Batch\tInitial\t12M')
        self.assertEqual(rows[0]['source_ref']['grid_cells'],[
            {'column':1,'span':1,'vertical_merge':''},
            {'column':2,'span':1,'vertical_merge':''},
            {'column':3,'span':1,'vertical_merge':''}])
        self.assertEqual(rows[0]['source_ref']['column_refinement'][0]['evidence'],
                         'short_raster_stroke_and_lower_grid')
        self.assertEqual(rows[1]['text'],'\tSpecifications')
        self.assertEqual(rows[1]['source_ref']['grid_cells'][1]['span'],2)
        self.assertTrue(rows[0]['source_ref']['ocr'])
        self.assertEqual(rows[0]['source_ref']['verification'],'ocr_unverified')

    def test_header_words_do_not_invent_a_missing_physical_rule(self):
        rows=[unit for _,unit in self._short_header_fixture(stroke=False)]
        self.assertEqual(rows[0]['source_ref']['grid_cells'][1]['span'],2)
        self.assertNotIn('column_refinement',rows[0]['source_ref'])

    def test_short_header_rule_does_not_cut_a_crossing_word(self):
        rows=[unit for _,unit in self._short_header_fixture(crossing=True)]
        self.assertEqual(rows[0]['source_ref']['grid_cells'][1]['span'],2)
        self.assertIn('Combined heading',rows[0]['text'])
        self.assertNotIn('column_refinement',rows[0]['source_ref'])

    def test_short_header_rule_requires_two_lower_confirmations(self):
        rows=[unit for _,unit in self._short_header_fixture(lower_rows=1)]
        self.assertEqual(rows[0]['source_ref']['grid_cells'][1]['span'],2)
        self.assertNotIn('column_refinement',rows[0]['source_ref'])
    def test_native_body_and_cells_preserve_empty_zero_dash(self):
        units,meta,limited=run_pdf(native_pdf())
        self.assertFalse(limited);self.assertEqual(meta['table_count'],1)
        body=[u for u in units if 'table' not in u['source_ref']]
        rows=[u for u in units if 'table' in u['source_ref']]
        self.assertIn('Product name: Fixture tablet','\n'.join(u['text'] for u in body))
        self.assertEqual(rows[1]['text'],'A01\t99.2%\t')
        self.assertEqual(rows[2]['text'],'A02\t0\t-')
        self.assertNotIn('99.2%','\n'.join(u['text'] for u in body))
        self.assertEqual(rows[1]['source_ref']['page'],1)
        self.assertEqual(rows[1]['source_ref']['cells'],[1,2,3])

    def test_table_identity_is_global_across_pages(self):
        units,meta,_=run_pdf(native_pdf(pages=2))
        ids={(u['source_ref']['page'],u['source_ref']['table']) for u in units if 'table' in u['source_ref']}
        self.assertEqual(ids,{(1,1),(2,2)})

    def test_scan_uses_ocr_and_keeps_cell_provenance_unverified(self):
        engine=FakeOCR();units,meta,limited=run_pdf(image_pdf(),engine_factory=lambda:(engine,'fixture_ocr'))
        self.assertEqual(meta['textless_pages'],[1]);self.assertEqual(meta['ocr_pages'],[1])
        self.assertEqual(meta['unreadable_pages'],[]);self.assertTrue(engine.closed)
        rows=[u for u in units if u['source_ref'].get('table')]
        self.assertGreaterEqual(len(rows),3)
        self.assertIn('A01\t99.2%\t',[u['text'] for u in rows])
        self.assertTrue(all(u['source_ref']['ocr'] and u['source_ref']['verification']=='ocr_unverified' for u in units))
        self.assertTrue(all('cell_bboxes' in u['source_ref'] for u in rows))

    def test_missing_engine_records_scan_failure_not_absent_evidence(self):
        engine=FakeOCR();engine.available=False
        units,meta,limited=run_pdf(image_pdf(),engine_factory=lambda:(engine,'unavailable'))
        self.assertEqual(units,[]);self.assertEqual(meta['ocr_unavailable_pages'],[1])
        self.assertEqual(meta['unreadable_pages'],[1]);self.assertFalse(limited)

    def test_partial_bounds_report_unprocessed_pages(self):
        units,meta,limited=run_pdf(native_pdf(pages=2),max_pages=1)
        self.assertTrue(limited);self.assertEqual(meta['processed_pages'],[1]);self.assertEqual(meta['pending_pages'],[2])

    def test_blank_pages_are_not_ocr_requests(self):
        writer=PdfWriter();writer.add_blank_page(600,800);out=io.BytesIO();writer.write(out)
        with patch('pdf_extraction._ocr_engine') as factory:
            units,meta,_=run_pdf(out.getvalue())
        factory.assert_not_called();self.assertEqual(meta['blank_pages'],[1]);self.assertEqual(units,[])

    def test_encrypted_document_stays_locked(self):
        writer=PdfWriter();writer.add_blank_page(600,800);writer.encrypt('fixture');out=io.BytesIO();writer.write(out)
        units,meta,_=run_pdf(out.getvalue())
        self.assertEqual(meta['status'],'encrypted');self.assertEqual(units,[])

    def test_main_extractor_and_ctd_recovered_scan_scope(self):
        source=_extract('fixture.pdf',native_pdf(),pdf_layout=True)
        self.assertEqual(source['status'],'ok');self.assertEqual(source['table_count'],1)
        self.assertTrue(any(u['source_ref'].get('table') for u in source['units']))
        source.update(textless_pages=[1],ocr_pages=[1],unreadable_pages=[])
        report=build_ctd_review([{'file_id':'fixture','name':'fixture.pdf','result':source}])
        self.assertNotIn('textless_pdf_pages',report['documents'][0]['limitations'])


if __name__=='__main__':unittest.main(verbosity=2)
