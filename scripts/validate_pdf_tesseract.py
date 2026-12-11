"""Real local Tesseract smoke test using only a generated synthetic scan.

Ubuntu CI installs Tesseract and its language data through apt before running
this test. Environments without the engine explicitly skip it; a skip does not
claim Linux OCR validation. No customer files or remote OCR services are used.
"""
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from document_insights import _row_unit
from pdf_extraction import (MAX_RENDER_PIXELS, TesseractOCR, extract_pdf,
                            _raster_table, _unread_raster_cells, _glyph_cell_crop)


class SparseTableProtocolChecks(unittest.TestCase):
    """The real smoke below must still exercise an installed Linux engine."""
    @staticmethod
    def ruled_image():
        from PIL import Image, ImageDraw
        image=Image.new('RGB',(900,1000),'white');draw=ImageDraw.Draw(image)
        for x in (60,320,840):draw.line((x,100,x,500),fill='black',width=3)
        for y in (100,300,500):draw.line((60,y,840,y),fill='black',width=3)
        return image

    @staticmethod
    def word(text,left,top,width=90,height=20):
        return {'text':text,'left':left,'top':top,'width':width,'height':height,'confidence':.92}

    @staticmethod
    def engine():
        engine=TesseractOCR.__new__(TesseractOCR)
        engine.command='tesseract';engine.languages='eng';engine.available=True
        return engine

    def test_sparse_pass_only_adds_words_inside_empty_physical_cells(self):
        image=self.ruled_image();primary=[self.word('Body',80,40)]
        sparse=[self.word('Result',600,200),self.word('Assay',100,350),self.word('99.2%',600,350),
                self.word('duplicate/conflict',601,351),self.word('Outside',80,700),
                self.word('Crossing divider',300,350,50)]
        original=deepcopy([primary,sparse]);engine=self.engine()
        with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout='Rotate: 0',returncode=0)), \
                patch.object(engine,'_data',side_effect=[primary,sparse]) as data:
            words,rotation=engine.recognize(image,30)
        self.assertEqual(data.call_count,2);self.assertEqual(data.call_args_list[1].kwargs,{'psm':11})
        self.assertEqual([word['text'] for word in words],['Body','Result','Assay','99.2%'])
        self.assertEqual(words[-1]['left'],600);self.assertEqual(words[-1]['top'],350)
        self.assertEqual([primary,sparse],original);self.assertEqual(rotation,0)
        self.assertEqual(words[-1]['recognition_pass'],'sparse_table_psm11')
        rows,_,count=_raster_table(image,words,1,0,_row_unit,'tesseract',rotation)
        self.assertEqual(count,1)
        self.assertEqual([row['text'] for _,row in rows],['\tResult','Assay\t99.2%'])
        for _,row in rows:
            self.assertEqual(row['source_ref']['verification'],'ocr_unverified')
            self.assertTrue(row['source_ref']['ocr'])
            self.assertEqual(row['source_ref']['bbox_units'],'upright_image_pixels')

    def test_primary_table_content_is_never_replaced_or_reocrd(self):
        image=self.ruled_image();primary=[self.word('Body',80,40),self.word('Existing',100,350)]
        self.assertEqual(_unread_raster_cells(image,primary),[])
        engine=self.engine()
        with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout='',returncode=0)), \
                patch.object(engine,'_data',return_value=primary) as data:
            words,_=engine.recognize(image,30)
        self.assertEqual(data.call_count,1);self.assertEqual(words,primary)

    def test_secondary_failure_preserves_primary_and_blank_cells(self):
        import subprocess
        image=self.ruled_image();primary=[self.word('Body',80,40)];engine=self.engine()
        with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout='',returncode=0)), \
                patch.object(engine,'_data',side_effect=[primary,subprocess.TimeoutExpired('tesseract',1)]):
            words,_=engine.recognize(image,30)
        self.assertEqual(words,primary)
        rows,_,_=_raster_table(image,words,1,0,_row_unit,'tesseract',0)
        self.assertEqual([row['text'] for _,row in rows],['\t','\t'])

    def test_no_grid_or_insufficient_remaining_budget_does_not_request_sparse_ocr(self):
        from PIL import Image
        for image,timeout in ((Image.new('RGB',(900,1000),'white'),30),(self.ruled_image(),3)):
            engine=self.engine();primary=[self.word('Body',80,40)]
            with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout='',returncode=0)), \
                    patch.object(engine,'_data',return_value=primary) as data:
                words,_=engine.recognize(image,timeout)
            self.assertEqual(data.call_count,1);self.assertEqual(words,primary)

    def test_both_passes_use_the_same_rotated_image_and_upright_coordinates(self):
        from PIL import Image
        image=Image.new('RGB',(100,200),'white');engine=self.engine()
        primary=[self.word('Body',10,10,20,10)];sparse=[self.word('99.2%',150,20,25,10)]
        seen=[]
        def read(path,timeout,**kwargs):
            with Image.open(path) as source:seen.append((source.size,kwargs.get('psm',3)))
            return sparse if kwargs.get('psm')==11 else primary
        with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout='Rotate: 90',returncode=0)), \
                patch('pdf_extraction._unread_raster_cells',return_value=[[100,0,200,100]]) as cells, \
                patch.object(engine,'_data',side_effect=read):
            words,rotation=engine.recognize(image,30)
        self.assertEqual(seen,[((200,100),3),((200,100),11)])
        self.assertEqual(cells.call_args.args[0].size,(200,100));self.assertEqual(rotation,90)
        self.assertEqual((words[-1]['left'],words[-1]['top']),(150,20))

    def test_data_pass_uses_requested_psm_and_literal_word_geometry(self):
        engine=self.engine()
        tsv='level\tleft\ttop\twidth\theight\tconf\ttext\n5\t600\t350\t90\t20\t92\t99.2%\n'
        with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout=tsv,returncode=0)) as run:
            words=engine._data(Path('fixture.png'),3,psm=11)
        command=run.call_args.args[0]
        self.assertEqual(command[command.index('--psm')+1],'11')
        self.assertEqual(words,[self.word('99.2%',600.,350.,90.,20.)])

    def test_unread_ink_cells_use_psm6_with_exact_page_offsets(self):
        from PIL import ImageDraw, ImageFont
        image=self.ruled_image();draw=ImageDraw.Draw(image);font=ImageFont.load_default(size=32)
        draw.text((100,350),'Assay',font=font,fill='black')
        draw.text((600,350),'99.2%',font=font,fill='black')
        primary=[self.word('Body',80,40)];headers=[self.word('Test',100,200),self.word('Result',600,200)]
        cells=_unread_raster_cells(image,primary);offsets=[]
        for cell in cells:
            prepared=_glyph_cell_crop(image,cell)
            if prepared:
                crop,offset=prepared;offsets.append(offset);crop.close()
        self.assertEqual(len(offsets),2)
        reads=[];engine=self.engine()
        def read(path,timeout,*,psm=3):
            reads.append((psm,timeout))
            if psm==3:return primary
            if psm==11:return headers
            index=sum(mode==6 for mode,_ in reads)-1
            x,y=offsets[index]
            return [self.word('Assay' if index==0 else '99.2%',(100 if index==0 else 600)-x,350-y)]
        with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout='',returncode=0)), \
                patch.object(engine,'_data',side_effect=read):
            words,rotation=engine.recognize(image,30)
        self.assertEqual([mode for mode,_ in reads],[3,11,6,6])
        self.assertTrue(all(0<limit<=3 for mode,limit in reads if mode==6))
        self.assertEqual([(w['text'],w['left'],w['top']) for w in words[-2:]],[('Assay',100,350),('99.2%',600,350)])
        self.assertTrue(all(w['recognition_pass']=='cell_psm6' for w in words[-2:]))
        rows,_,_=_raster_table(image,words,1,0,_row_unit,'tesseract',rotation)
        self.assertEqual([row['text'] for _,row in rows],['Test\tResult','Assay\t99.2%'])
        self.assertTrue(all(row['source_ref']['verification']=='ocr_unverified' for _,row in rows))

    def test_source_blank_and_empty_cell_ocr_result_are_never_filled(self):
        from PIL import ImageDraw, ImageFont
        image=self.ruled_image();draw=ImageDraw.Draw(image)
        draw.text((100,350),'Unread source',font=ImageFont.load_default(size=32),fill='black')
        primary=[self.word('Body',80,40)];headers=[self.word('Test',100,200),self.word('Result',600,200)]
        reads=[];engine=self.engine()
        def read(path,timeout,*,psm=3):
            reads.append(psm)
            return primary if psm==3 else headers if psm==11 else []
        with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout='',returncode=0)), \
                patch.object(engine,'_data',side_effect=read):
            words,rotation=engine.recognize(image,30)
        self.assertEqual(reads,[3,11,6])  # blank bottom-right cell is not sent to OCR
        rows,_,_=_raster_table(image,words,1,0,_row_unit,'tesseract',rotation)
        self.assertEqual([row['text'] for _,row in rows],['Test\tResult','\t'])
        self.assertEqual(words,primary+[{**w,'recognition_pass':'sparse_table_psm11'} for w in headers])

    def test_cell_pass_count_is_bounded_even_when_every_result_is_empty(self):
        from PIL import Image
        engine=self.engine();image=Image.new('RGB',(4000,600),'white');modes=[]
        def read(path,timeout,*,psm=3):modes.append(psm);return []
        cells=[[n*150,100,n*150+100,200] for n in range(20)]
        def glyph(source,cell):return Image.new('RGB',(80,80),'white'),(cell[0]+10,cell[1]+10)
        with patch('pdf_extraction.subprocess.run',return_value=SimpleNamespace(stdout='',returncode=0)), \
                patch('pdf_extraction._unread_raster_cells',return_value=cells), \
                patch('pdf_extraction._glyph_cell_crop',side_effect=glyph), \
                patch.object(engine,'_data',side_effect=read):
            words,_=engine.recognize(image,30)
        self.assertEqual(modes.count(6),12);self.assertEqual(words,[])


def synthetic_scan():
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1600, 1200), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=48)
    for y, text in [
        (70, "SYNTHETIC DOCUMENT RECOGNITION CHECK"),
        (155, "Product name: Example Tablets"),
        (240, "Quality report for a generated example only."),
        (325, "Source values require original document review."),
        (410, "This page contains no customer information."),
    ]:
        draw.text((80, y), text, font=font, fill="black")
    # Explicit ruled cells provide a known coordinate target. The reported
    # value occurs only in the right-hand data cell, not in the body prose.
    for y in (565, 765, 965):
        draw.line((80, y, 1520, y), fill="black", width=6)
    for x in (80, 800, 1520):
        draw.line((x, 565, x, 965), fill="black", width=6)
    for position, text in [
        ((125, 625), "Test"), ((845, 625), "Result"),
        ((125, 825), "Assay"), ((845, 825), "99.2%"),
    ]:
        draw.text(position, text, font=font, fill="black")
    output = io.BytesIO()
    # PIL writes an image-only PDF here; there is no selectable text layer.
    image.save(output, format="PDF", resolution=144.0)
    return output.getvalue()


class ActualTesseractPDFSmoke(unittest.TestCase):
    @staticmethod
    def unavailable(reason):
        if os.environ.get('VCC_REQUIRE_TESSERACT') == '1':
            raise AssertionError(reason)
        raise unittest.SkipTest(reason)

    @classmethod
    def setUpClass(cls):
        if not shutil.which("tesseract"):
            cls.unavailable("Tesseract is not installed; real Linux OCR smoke was not executed.")
        engine = TesseractOCR()
        try:
            if not engine.available:
                cls.unavailable("Tesseract language data is unavailable; real OCR smoke was not executed.")
            if "eng" not in engine.languages.split("+"):
                cls.unavailable("English Tesseract language data is unavailable; synthetic OCR smoke was not executed.")
        finally:
            engine.close()

    def test_image_pdf_reaches_real_tesseract_with_literal_value_and_cell_coordinates(self):
        from pypdf import PdfReader

        content = synthetic_scan()
        reader = PdfReader(io.BytesIO(content))
        self.assertEqual((reader.pages[0].extract_text() or "").strip(), "")
        engine=TesseractOCR();actual_data=engine._data;trace=[]
        def diagnostic_data(path,timeout,*,psm=3):
            from PIL import Image
            with Image.open(path) as source:size=list(source.size)
            words=actual_data(path,timeout,psm=psm)
            trace.append({'pass':psm,'image':Path(path).name,'size':size,'words':words})
            return words
        with patch.object(engine,'_data',side_effect=diagnostic_data):
            units, metadata, truncated = extract_pdf(
                content, max_pages=2, max_chars=20000, max_units=100,
                row_unit=_row_unit, pdf_layout=True, time_budget=60,
                engine_factory=lambda: (engine, "tesseract"),
            )
        self.assertFalse(truncated)
        self.assertEqual(metadata["pdf_pages"], 1)
        self.assertEqual(metadata["processed_pages"], [1])
        self.assertEqual(metadata["ocr_pages"], [1])
        self.assertEqual(metadata["ocr_engine"], "tesseract")
        for key in ("unreadable_pages", "ocr_unavailable_pages", "ocr_failed_pages", "pending_pages"):
            self.assertEqual(metadata[key], [], key)
        self.assertTrue(units)
        for unit in units:
            self.assertEqual(unit["source_ref"]["page"], 1)
            self.assertTrue(unit["source_ref"]["ocr"])
            self.assertEqual(unit["source_ref"]["verification"], "ocr_unverified")
            self.assertEqual(unit["source_ref"]["extraction_method"], "tesseract")
        self.assertRegex("\n".join(unit["text"] for unit in units), r"99\.2\s*%",
                         msg='Generated fixture OCR diagnostics only: '+json.dumps(trace,ensure_ascii=False))

        # Checking the known value's own cell catches orientation/coordinate
        # mismatches that a text-only OCR assertion would miss.
        rows = [unit for unit in units if unit["source_ref"].get("table")
                and re.search(r"99\.2\s*%", unit["text"])]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        reference = row["source_ref"]
        self.assertEqual(reference["bbox_units"], "upright_image_pixels")
        cells = row["text"].split("\t")
        index = next(index for index, cell in enumerate(cells) if re.search(r"99\.2\s*%", cell))
        box = reference["cell_bboxes"][index]
        self.assertEqual(len(box), 4)
        self.assertTrue(all(isinstance(value, (int, float)) and math.isfinite(value) for value in box))
        self.assertLess(box[0], box[2])
        self.assertLess(box[1], box[3])
        table_box = reference["bbox"]
        self.assertGreater((box[0] + box[2]) / 2, (table_box[0] + table_box[2]) / 2)

        page = reader.pages[0]
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        scale = min(200 / 72, math.sqrt(MAX_RENDER_PIXELS / (width * height)))
        rendered_width, rendered_height = math.ceil(width * scale), math.ceil(height * scale)
        rotation = reference.get("page_rotation_clockwise", 0)
        self.assertIn(rotation, (0, 90, 180, 270))
        if rotation in (90, 270):
            rendered_width, rendered_height = rendered_height, rendered_width
        self.assertGreaterEqual(box[0], 0)
        self.assertGreaterEqual(box[1], 0)
        self.assertLessEqual(box[2], rendered_width + 1)
        self.assertLessEqual(box[3], rendered_height + 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
