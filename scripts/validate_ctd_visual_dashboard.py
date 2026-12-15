"""Presentation safety, source counts and source-preserving CTD navigation."""
from copy import deepcopy
from base64 import b64decode
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from ctd_visual_dashboard import STYLE, category_cards, review_passport, field_distribution, mini_stats
from ctd_overview import CATEGORIES


class Tags(HTMLParser):
    def __init__(self,html):
        super().__init__();self.tags=[];self.feed(html)
    def handle_starttag(self,tag,attrs):self.tags.append((tag,dict(attrs)))


def overview():
    return {'title':'Synthetic product','intro':'Active ingredient: Synthetic API',
            'categories':[{'key':key,'title':ko,'subgroups':list(subko),'status':'identified' if index<4 else 'not_identified',
                           'sources':[{'location':str(n)} for n in range(index)],'facts':['Example stated amount 25 mg'] if index<4 else [],
                           'identified_subgroups':[],'records':[],'evidence_level':'quality_narrative' if key=='stability' else 'related_content',
                           'summary':'FULL_GENERATED_SUMMARY_REMAINS_IN_CLOSED_DETAILS'}
                          for index,(key,ko,en,subko,suben) in enumerate(CATEGORIES)]}


class VisualDashboardChecks(unittest.TestCase):
    def test_seven_cards_keep_actual_location_counts_and_background_scope(self):
        source=overview();before=deepcopy(source);html=category_cards(source);tags=Tags(html)
        cards=[attrs for tag,attrs in tags.tags if tag=='article' and attrs.get('class')=='ctdv-card']
        self.assertEqual([c['data-category'] for c in cards],[c[0] for c in CATEGORIES])
        self.assertEqual([int(c['data-source-count']) for c in cards],list(range(7)))
        self.assertIn('관련 서술',html);self.assertIn('품질·제제개발 내 설명',html)
        self.assertNotIn('FULL_GENERATED_SUMMARY',html)
        self.assertIn('시험 수·자료 충족률·승인 가능성을 뜻하지 않습니다',html)
        self.assertEqual(source,before)

    def test_counts_are_not_rewritten_into_percentages_or_pass_decisions(self):
        source=overview();source['categories'][0]['sources']=[{}]*12
        html=category_cards(source)
        self.assertIn('data-source-count="12"',html)
        self.assertNotIn('12%',html);self.assertNotIn('Pass',html);self.assertNotIn('승인 완료',html)
        self.assertIn('data-evidence="not_identified"',html)

    def test_untrusted_titles_and_fact_text_cannot_create_nodes(self):
        source=overview();attack='<script>bad()</script><img src="https://invalid.test/x" onerror="bad()">'
        source['title']=attack;source['categories'][0]['title']=attack;source['categories'][0]['facts']=[attack]
        html=category_cards(source);tags=Tags(html)
        self.assertNotIn('script',{tag for tag,_ in tags.tags})
        images=[attrs for tag,attrs in tags.tags if tag=='img']
        self.assertEqual(len(images),7)
        self.assertTrue(all(img.get('src','').startswith('data:image/svg+xml;base64,') for img in images))
        self.assertIn('&lt;script&gt;',html)

    def test_icons_use_sanitizer_safe_images_with_explicit_svg_paint(self):
        tags=Tags(category_cards(overview()))
        self.assertFalse(any(tag=='svg' for tag,_ in tags.tags))
        images=[attrs for tag,attrs in tags.tags if tag=='img']
        self.assertEqual(len(images),7)
        for img in images:
            self.assertEqual(img['alt'],'')
            svg=b64decode(img['src'].split(',',1)[1]).decode('utf-8')
            self.assertIn('xmlns="http://www.w3.org/2000/svg"',svg)
            self.assertIn('stroke="#',svg);self.assertIn('fill="none"',svg)
            self.assertNotIn('currentColor',svg)

    def test_passport_counts_controls_and_catalog_items_without_changing_blanks(self):
        controls=[{'id':str(i),'test':'Assay','result':value,'document_id':'synthetic',
                   'source_ref':{'format':'pdf','page':1,'table':1,'row':2},'criterion':'95–105%'}
                  for i,value in enumerate(['','0','ND','-'])]
        quality={'controls':controls,'identity':{'strength':[{'value':'25 mg'}]}}
        before=deepcopy(quality);html=review_passport(overview(),{'documents':[{},{}]},quality)
        self.assertIn('관리 기록',html);self.assertIn('<strong>2</strong>',html)
        self.assertIn('<strong>4</strong>',html);self.assertIn('<span>25 mg</span>',html)
        self.assertEqual(quality,before)

    def test_field_distribution_describes_scoped_counts_not_readiness(self):
        facts=[{'category':'api'}]*2+[{'category':'formula'}]*3;before=deepcopy(facts)
        html=field_distribution(facts);tags=Tags(html)
        cells=[attrs for _,attrs in tags.tags if attrs.get('class')=='ctdv-domain']
        self.assertEqual({c['data-domain']:int(c['data-count']) for c in cells},{'api':2,'formula':3})
        self.assertIn('--amount:66.6667%',html);self.assertIn('--amount:100.0000%',html)
        self.assertNotIn('완료',html);self.assertEqual(facts,before)

    def test_empty_models_do_not_generate_example_records(self):
        self.assertEqual(field_distribution([]),'')
        html=category_cards({'categories':[]})
        self.assertNotIn('ctdv-card"',html)
        self.assertIn('<strong>0</strong>',mini_stats(((0,'원문 빈칸','blank'),)))

    def test_motion_is_finite_and_respects_reduced_motion(self):
        self.assertIn('prefers-reduced-motion:reduce',STYLE)
        self.assertIn('animation:none!important',STYLE)
        self.assertNotIn('infinite',STYLE)

    def test_overview_shows_selected_summary_and_keeps_sources_closed(self):
        o=overview()
        page=AppTest.from_string('''
import streamlit as st
from ctd_review_ui import _overview
_overview({'documents':[],'sections':[]},[],'ko',st.session_state['overview'])
''',default_timeout=30)
        page.session_state['overview']=o;page.run()
        self.assertFalse(page.exception,[x.message for x in page.exception])
        self.assertTrue(any('ctdv-grid' in x.proto.body for x in page.get('html')))
        self.assertTrue(any('FULL_GENERATED_SUMMARY' in x.proto.body for x in page.get('html')))
        self.assertTrue(all(not x.proto.expanded for x in page.expander))
        self.assertTrue(any(x.label=='핵심 요약 받기' for x in page.get('download_button')))


if __name__=='__main__':unittest.main(verbosity=2)
