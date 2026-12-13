"""Visual shell integration: source-bound counts, navigation and motion choice."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from vcc_session_visuals import session_snapshot, session_board_html
from vcc_design import motion_style

APP=Path(__file__).resolve().parents[1]/'streamlit_app.py'


def clean(page):
    page.run(timeout=45)
    assert not page.exception,[e.message for e in page.exception]
    return page


def markup(page):
    return '\n'.join(str(e.proto.body) for e in page.get('html'))+'\n'+'\n'.join(e.value for e in page.markdown)


class VisualShellChecks(unittest.TestCase):
    def test_no_uploaded_document_never_produces_demo_data_counts(self):
        snapshot=session_snapshot([])
        self.assertEqual(snapshot['documents'],0)
        self.assertIsNone(snapshot['fields']);self.assertIsNone(snapshot['tests'])
        html=session_board_html(snapshot)
        self.assertEqual(html.count('<strong>—</strong>'),4)
        self.assertIn('문서를 넣으면',html)

    def test_snapshot_only_uses_analysis_matching_the_current_documents(self):
        records=[{'file_id':'a','result':{'pdf_pages':36}}]
        analysis={'report':{'documents':[{'id':'b'}]},'intelligence':{'quality':{'controls':[{}]}},
                  'document_data':{'structured_data':{'facts':[{}]}}}
        snapshot=session_snapshot(records,analysis)
        self.assertFalse(snapshot['analysis_linked']);self.assertIsNone(snapshot['tests'])
        self.assertEqual(snapshot['pages'],36)
        analysis['report']['documents'][0]['id']='a'
        quality=analysis['intelligence']['quality'];quality['controls']=[]
        quality['identity']={'product':[{'value':'<unsafe>'}]}
        original=deepcopy(analysis);snapshot=session_snapshot(records,analysis)
        self.assertTrue(snapshot['analysis_linked']);self.assertEqual(snapshot['fields'],1)
        html=session_board_html(snapshot)
        self.assertIn('&lt;unsafe&gt;',html);self.assertNotIn('<unsafe>',html)
        self.assertEqual(analysis,original)

    def test_home_uses_the_existing_nora_character_and_working_main_routes(self):
        for lang in ('ko','en'):
            page=AppTest.from_file(str(APP),default_timeout=45);page.query_params['lang']=lang;clean(page)
            html=markup(page)
            self.assertIn('vcc-nora__greeting',html);self.assertIn('data:image/png;base64,',html)
            self.assertIn('vcc-session-board',html)
            page.button(key='landing_ctd_button').click();clean(page)
            self.assertEqual(page.session_state['active_page'],'ctd')

    def test_motion_choice_survives_returning_home_and_navigation(self):
        page=AppTest.from_file(str(APP),default_timeout=45)
        page.query_params.update({'enter':'1','page':'extract','lang':'ko'});clean(page)
        page.toggle(key='vcc_motion').set_value(False);clean(page)
        self.assertFalse(page.session_state['vcc_motion_preference'])
        self.assertIn('animation:none!important',markup(page))
        page.button(key='workspace_home').click();clean(page)
        self.assertIn('vcc-nora--still',markup(page))
        self.assertNotIn('class="vcc-nora__greeting"',markup(page))
        page.button(key='landing_method_button').click();clean(page)
        self.assertFalse(page.toggle(key='vcc_motion').value)
        self.assertFalse(page.session_state['vcc_motion_preference'])

    def test_core_workspaces_retain_navigation_with_nora_and_no_exceptions(self):
        for route in ('method','validation','extract','reference','studio'):
            page=AppTest.from_file(str(APP),default_timeout=45)
            page.query_params.update({'enter':'1','page':route,'lang':'ko'});clean(page)
            self.assertIn('vcc-nora',markup(page),route)
        self.assertTrue(motion_style(True));self.assertTrue(motion_style(False))

    def test_workspace_header_is_html_not_markdown_code(self):
        for route in ('method','validation'):
            for language in ('ko','en'):
                with self.subTest(route=route,language=language):
                    page=AppTest.from_file(str(APP),default_timeout=45)
                    page.query_params.update({'enter':'1','page':route,'lang':language});clean(page)
                    header=[element.proto.body for element in page.get('html')
                            if 'class="vcc-workspace-header"' in element.proto.body]
                    self.assertEqual(len(header),1)
                    self.assertIn('class="vcc-nora vcc-nora--compact"',header[0])
                    self.assertIn('data:image/png;base64,',header[0])
                    self.assertFalse(any('<header class="vcc-workspace-header"' in element.value
                                         for element in page.markdown))


if __name__=='__main__':unittest.main(verbosity=2)
