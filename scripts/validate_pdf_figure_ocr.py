"""Synthetic checks for supplemental native-PDF figure OCR and provenance."""
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from PIL import Image,ImageDraw
from pypdf import PdfReader,PdfWriter
from pypdf.generic import DecodedStreamObject,DictionaryObject,NameObject,NumberObject
from document_insights import _row_unit
from pdf_extraction import extract_pdf
from pdf_figure_ocr import figure_candidates, _diagram_like
from validate_pdf_extraction import native_pdf,image_pdf,FakeOCR


def mixed_pdf(*, photo=False, grey_table=False):
    writer=PdfWriter();writer.add_page(PdfReader(io.BytesIO(native_pdf())).pages[0]);page=writer.pages[0]
    image=Image.new('RGB',(600,400),'#888888' if photo else 'white')
    if not photo:
        draw=ImageDraw.Draw(image)
        ink='#999999' if grey_table else 'black'
        draw.rectangle((50,50,550,150),outline=ink,width=3)
        draw.rectangle((50,230,550,350),outline=ink,width=3)
        draw.line((300,150,300,230),fill=ink,width=3)
        draw.text((70,80),'Kneading 220 rpm',fill=ink);draw.text((70,260),'Time 100 sec',fill=ink)
    obj=DecodedStreamObject();obj.set_data(image.tobytes())
    obj.update({NameObject('/Type'):NameObject('/XObject'),NameObject('/Subtype'):NameObject('/Image'),
                NameObject('/Width'):NumberObject(600),NameObject('/Height'):NumberObject(400),
                NameObject('/ColorSpace'):NameObject('/DeviceRGB'),NameObject('/BitsPerComponent'):NumberObject(8)})
    page['/Resources'][NameObject('/XObject')]=DictionaryObject({NameObject('/Figure'):writer._add_object(obj)})
    existing=page.get_contents().get_data()
    stream=DecodedStreamObject();stream.set_data(existing+b'\nq 300 0 0 200 150 200 cm /Figure Do Q')
    page[NameObject('/Contents')]=writer._add_object(stream)
    out=io.BytesIO();writer.write(out);return out.getvalue()


class FigureEngine:
    available=True
    def __init__(self,*,rotation=0,fail=False,signature=False):
        self.calls=[];self.closed=False;self.rotation=rotation;self.fail=fail;self.signature=signature
    def recognize(self,image,timeout):
        self.calls.append(image.size)
        if self.fail:raise RuntimeError('Synthetic OCR failure')
        labels=[('Jane',20,20),('Smith',100,20)] if self.signature else [('Kneading',20,20),('220rpm',140,20),('100sec',20,80)]
        return [dict(text=text,left=x,top=y,width=70,height=16,confidence=.99) for text,x,y in labels],self.rotation
    def close(self):self.closed=True


def extract(content,engine,**limits):
    return extract_pdf(content,max_pages=10,max_chars=limits.get('max_chars',300000),
                       max_units=limits.get('max_units',2000),row_unit=_row_unit,pdf_layout=True,
                       engine_factory=lambda:(engine,'synthetic_local'))


class FigureOCRChecks(unittest.TestCase):
    def test_native_body_and_tables_are_unchanged_and_figure_is_added(self):
        content=mixed_pdf();engine=FigureEngine()
        with patch('pdf_figure_ocr.figure_candidates',return_value=([],[])):
            baseline,_,_=extract(content,FigureEngine())
        units,meta,limited=extract(content,engine)
        native=[u for u in units if u['source_ref'].get('text_mode')!='ocr_figure']
        figures=[u for u in units if u['source_ref'].get('text_mode')=='ocr_figure']
        self.assertEqual(native,baseline);self.assertFalse(limited)
        self.assertEqual(len(figures),1);self.assertIn('220rpm',figures[0]['text']);self.assertIn('100sec',figures[0]['text'])
        self.assertEqual(meta['ocr_pages'],[]);self.assertEqual(meta['figure_ocr_pages'],[1])
        self.assertTrue(engine.closed);self.assertEqual(len(engine.calls),1)
        self.assertLess(engine.calls[0][0],1667);self.assertLess(engine.calls[0][1],2223)

    def test_crop_pixel_coordinates_never_replace_pdf_point_bbox(self):
        units,_,_=extract(mixed_pdf(),FigureEngine(rotation=90));ref=units[-1]['source_ref']
        self.assertEqual(ref['bbox'],[150.,400.,450.,600.])
        self.assertEqual(ref['figure_bbox_units'],'pdf_points')
        self.assertEqual(ref['crop_bbox_units'],'rendered_page_pixels')
        self.assertEqual(ref['ocr_bbox_units'],'upright_crop_image_pixels')
        self.assertEqual(ref['ocr_rotation_clockwise'],90)
        self.assertTrue(ref['ocr']);self.assertEqual(ref['verification'],'ocr_unverified')
        self.assertEqual(ref['content_scope'],'embedded_figure')
        self.assertFalse(ref['approved_specification_inferred'])
        self.assertTrue(ref['ocr_words']);self.assertEqual(ref['ocr_confidence'],.99)

    def test_unavailable_ocr_is_region_failure_not_unreadable_native_page(self):
        engine=FigureEngine();engine.available=False
        units,meta,_=extract(mixed_pdf(),engine)
        self.assertTrue(units);self.assertEqual(meta['unreadable_pages'],[])
        self.assertEqual(meta['ocr_unavailable_pages'],[]);self.assertEqual(len(meta['figure_ocr_unavailable_regions']),1)
        self.assertEqual(engine.calls,[])

    def test_failed_ocr_never_discards_native_units(self):
        units,meta,_=extract(mixed_pdf(),FigureEngine(fail=True))
        self.assertTrue(any('99.2%' in u['text'] for u in units))
        self.assertEqual(meta['unreadable_pages'],[]);self.assertEqual(meta['figure_ocr_pages'],[])
        self.assertEqual(meta['figure_ocr_failed_regions'][0]['reason'],'figure_ocr_failed')

    def test_candidate_failure_is_explicit_and_keeps_native_evidence(self):
        with patch('pdf_figure_ocr.figure_candidates',side_effect=RuntimeError('Fixture failure')):
            units,meta,_=extract(mixed_pdf(),FigureEngine())
        self.assertTrue(any('99.2%' in u['text'] for u in units))
        self.assertEqual(meta['figure_ocr_failed_regions'],[{'page':1,'reason':'figure_candidate_failed'}])
        self.assertEqual(meta['unreadable_pages'],[])

    def test_clipped_figure_text_is_marked_partial_without_clipping_native_rows(self):
        content=mixed_pdf()
        with patch('pdf_figure_ocr.figure_candidates',return_value=([],[])):
            native,_,_=extract(content,FigureEngine())
        units,_,limited=extract(content,FigureEngine(),max_chars=sum(len(u['text']) for u in native)+12)
        self.assertTrue(limited);self.assertEqual(units[:-1],native)
        self.assertTrue(units[-1]['truncated']);self.assertEqual(len(units[-1]['text']),12)

    def test_invalid_crop_word_geometry_is_rejected_without_native_loss(self):
        engine=FigureEngine()
        engine.recognize=lambda image,timeout:([dict(text='Outside',left=99999,top=0,width=70,height=15),
                                                dict(text='220rpm',left=0,top=0,width=70,height=15)],0)
        units,meta,_=extract(mixed_pdf(),engine)
        self.assertTrue(any('99.2%' in u['text'] for u in units))
        self.assertEqual(meta['figure_ocr_failed_regions'][0]['reason'],'figure_ocr_failed')
        self.assertFalse(any(u['source_ref'].get('text_mode')=='ocr_figure' for u in units))

    def test_continuous_tone_photo_is_skipped_before_ocr(self):
        engine=FigureEngine();units,meta,_=extract(mixed_pdf(photo=True),engine)
        self.assertTrue(units);self.assertEqual(engine.calls,[])
        self.assertEqual(meta['figure_ocr_skipped_regions'][0]['reason'],'continuous_tone_photo')

    def test_grey_raster_table_is_read_without_changing_native_evidence(self):
        content=mixed_pdf(grey_table=True)
        with patch('pdf_figure_ocr.figure_candidates',return_value=([],[])):
            baseline,_,_=extract(content,FigureEngine())
        engine=FigureEngine();units,meta,limited=extract(content,engine)
        native=[unit for unit in units if unit['source_ref'].get('text_mode')!='ocr_figure']
        figures=[unit for unit in units if unit['source_ref'].get('text_mode')=='ocr_figure']
        self.assertFalse(limited);self.assertEqual(native,baseline)
        self.assertEqual(len(engine.calls),1);self.assertEqual(len(figures),1)
        self.assertIn('220rpm',figures[0]['text'])
        self.assertEqual(figures[0]['source_ref']['verification'],'ocr_unverified')
        self.assertEqual(meta['figure_ocr_skipped_regions'],[])

    def test_blank_and_near_white_images_remain_blank(self):
        for color in ('white','#f9f9f9'):
            with self.subTest(color=color):
                self.assertEqual(_diagram_like(Image.new('RGB',(600,400),color)),(False,'blank_figure'))
        noise=Image.new('RGB',(600,400),'white')
        ImageDraw.Draw(noise).point((20,20),fill='#999999')
        self.assertEqual(_diagram_like(noise),(False,'blank_figure'))

    def test_grey_exception_does_not_admit_dark_or_large_continuous_tone_regions(self):
        for color in ('#888888','#101010'):
            with self.subTest(color=color):
                self.assertEqual(_diagram_like(Image.new('RGB',(600,400),color)),(False,'continuous_tone_photo'))
        pale=Image.new('RGB',(600,400),'white')
        draw=ImageDraw.Draw(pale)
        # A large bright photographic/shaded region has no near-black ink,
        # but it is not sparse print on white paper.
        for x in range(300):
            shade=150+x//6
            draw.line((x,0,x,399),fill=(shade,shade,shade))
        self.assertFalse(_diagram_like(pale)[0])

    def test_signature_only_recognition_is_not_added_as_document_content(self):
        units,meta,_=extract(mixed_pdf(),FigureEngine(signature=True))
        self.assertFalse(any(u['source_ref'].get('text_mode')=='ocr_figure' for u in units))
        self.assertEqual(meta['figure_ocr_failed_regions'][0]['reason'],'no_usable_figure_text')

    def test_native_character_overlap_and_signature_caption_skip_candidates(self):
        image=dict(x0=50,top=50,x1=550,bottom=350)
        def word(text,top):return dict(text=text,x0=100,x1=200,top=top,bottom=top+12)
        page=SimpleNamespace(width=600,height=800,images=[image],extract_words=lambda:[word('x'*81,100)])
        candidates,skipped=figure_candidates(page)
        self.assertEqual(candidates,[]);self.assertEqual(skipped[0]['reason'],'figure_text_already_native')
        page.extract_words=lambda:[word('Signature',360)]
        candidates,skipped=figure_candidates(page)
        self.assertEqual(candidates,[]);self.assertEqual(skipped[0]['reason'],'photograph_or_signature_caption')

    def test_small_images_and_duplicate_masks_do_not_create_extra_requests(self):
        image=dict(x0=50,top=50,x1=550,bottom=350)
        page=SimpleNamespace(width=600,height=800,images=[image,dict(image),dict(x0=0,top=0,x1=100,bottom=50)],extract_words=lambda:[])
        self.assertEqual(len(figure_candidates(page)[0]),1)

    def test_document_limit_records_pending_figure_without_ocr(self):
        engine=FigureEngine();_,meta,limited=extract(mixed_pdf(),engine,max_units=2)
        self.assertTrue(limited);self.assertEqual(engine.calls,[])
        self.assertEqual(meta['figure_ocr_pending_regions'][0]['reason'],'document_limit')

    def test_full_scan_path_does_not_receive_supplemental_figure_ocr(self):
        units,meta,_=extract(image_pdf(),FakeOCR())
        self.assertTrue(units);self.assertEqual(meta['ocr_pages'],[1])
        self.assertEqual(meta['figure_ocr_candidate_regions'],[])
        self.assertEqual(meta['figure_ocr_pages'],[])


if __name__=='__main__':unittest.main(verbosity=2)
