"""Synthetic checks for mismatch diagnostics and unchanged comparison behavior."""
import copy
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

from dissolution_graphs import DISSOLUTION, compare, diagnose_grid, parse_csv
from dissolution_graphs_ui import show_grid_issue


def row(role, lot, unit, hour, *, method='M', condition='C', run='R'):
    return dict(method=method, condition=condition, run=run, role=role, lot=lot,
                unit=unit, hour=float(hour), released_pct=50.)


class GridDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row('reference','A','U1',1),row('reference','A','U1',2),
                     row('reference','A','U2',1),row('test','B','U1',1),
                     row('test','B','U1',3),row('test','other','U1',9),
                     row('test','B','U1',8,run='other')]

    def test_selected_union_and_original_compare_remains_blocked(self):
        original = copy.deepcopy(self.rows)
        result = diagnose_grid(self.rows,'M','C','R','A','B')
        self.assertEqual(result['reason'],'grid')
        profiles = {(p['role'],p['unit']):p for p in result['profiles']}
        self.assertEqual(profiles[('reference','U1')]['observed'],[1.,2.])
        self.assertEqual(profiles[('reference','U1')]['missing_examples'],[3.])
        self.assertEqual(profiles[('reference','U2')]['missing_examples'],[2.,3.])
        self.assertEqual(profiles[('test','U1')]['missing_examples'],[2.])
        self.assertEqual(profiles[('test','U1')]['missing_count'],1)
        with self.assertRaisesRegex(ValueError, '^grid$'):
            compare(self.rows,'M','C','R','A','B')
        self.assertEqual(self.rows,original)

    def test_missing_group_and_same_single_point_are_distinct(self):
        missing = [row('reference','A','U1',1)]
        single = missing + [row('test','B','U1',1)]
        self.assertEqual(diagnose_grid(missing,'M','C','R','A','B')['reason'],'missing_group')
        self.assertEqual(diagnose_grid(single,'M','C','R','A','B')['reason'],'insufficient_points')
        for rows, code in [(missing,'missing_group'),(single,'grid')]:
            with self.assertRaisesRegex(ValueError, '^'+code+'$'):
                compare(rows,'M','C','R','A','B')

    def test_matching_grid_still_calculates(self):
        rows=[row(role,lot,'U1',hour) for role,lot in [('reference','A'),('test','B')] for hour in (1,2)]
        self.assertEqual(diagnose_grid(rows,'M','C','R','A','B')['reason'],'ok')
        values, counts=compare(rows,'M','C','R','A','B')
        self.assertEqual([v['delta'] for v in values],[0.,0.])
        self.assertEqual(counts,{'reference':1,'test':1})

    def test_two_thousand_rows_bounded_examples_and_precise_counts(self):
        content=','.join(DISSOLUTION)+'\n'+'\n'.join(
            f'M,C,{role},{lot},R,U1,{hour},50'
            for role,lot,hours in [('reference','A',range(1000)),('test','B',range(1000,2000))]
            for hour in hours)
        rows=parse_csv(content,DISSOLUTION)
        result=diagnose_grid(rows,'M','C','R','A','B')
        self.assertEqual([p['missing_count'] for p in result['profiles']],[1000,1000])
        self.assertEqual([len(p['missing_examples']) for p in result['profiles']],[20,20])
        self.assertEqual([len(p['observed']) for p in result['profiles']],[1000,1000])

    def test_bilingual_messages_table_and_no_table_for_other_errors(self):
        for lang in ('en','ko'):
            with self.subTest(lang=lang), patch('dissolution_graphs_ui.st') as fake:
                show_grid_issue(self.rows,'M','C','R','A','B',lang)
                self.assertIn('합집합' if lang=='ko' else 'union',fake.caption.call_args.args[0])
                self.assertIn('보간' if lang=='ko' else 'No interpolation',fake.warning.call_args.args[0])
                frame=fake.dataframe.call_args.args[0]
                self.assertEqual(len(frame),3)
                self.assertEqual(frame.iloc[0,4],1)
            for rows, term in [([row('reference','A','U1',1)], '자료가 없습니다' if lang=='ko' else 'no data'),
                               ([row('reference','A','U1',1),row('test','B','U1',1)], '하나뿐' if lang=='ko' else 'single')]:
                with self.subTest(lang=lang,term=term), patch('dissolution_graphs_ui.st') as fake:
                    show_grid_issue(rows,'M','C','R','A','B',lang)
                    self.assertIn(term,fake.warning.call_args.args[0])
                    fake.dataframe.assert_not_called()

    def test_streamlit_renders_mismatch_table_in_both_languages(self):
        for lang in ('ko','en'):
            with self.subTest(lang=lang):
                script = ("from dissolution_graphs_ui import show_grid_issue\n"
                          "rows=[dict(method='M',condition='C',run='R',role=role,lot=lot,unit='U1',hour=hour,released_pct=50.) for role,lot,hour in [('reference','A',1.),('reference','A',2.),('test','B',1.),('test','B',3.)]]\n"
                          f"show_grid_issue(rows,'M','C','R','A','B',{lang!r})\n")
                app=AppTest.from_string(script,default_timeout=10).run()
                self.assertEqual(len(app.exception),0)
                self.assertEqual(len(app.dataframe),1)
                self.assertEqual(len(app.dataframe[0].value),2)
                self.assertIn('합집합' if lang=='ko' else 'union',app.caption[0].value)


if __name__=='__main__':
    unittest.main()
