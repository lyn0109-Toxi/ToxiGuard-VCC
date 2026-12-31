"""Independent source-based regression checks. Only synthetic data is used."""
import csv
from io import StringIO
from pathlib import Path
import sys
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest
from regulatory_basis import SOURCES, TOPICS, REVIEWED, body_locations, reference_memo, source_csv
from validation_extension import (
    q3a_threshold_frame, q3b_threshold_frame, compare_impurity_ql,
    elemental_scope_frame, apply_q3d_pde_limits, _element_gate, _route_pde,
)

# Independent transcription of ICH Q3D(R2) Table A.2.1, in µg/day.
# Element, class, oral, parenteral, inhalation. Chromium inhalation is 3.
PDE = """Cd 1 5 2 3
Pb 1 5 5 5
As 1 15 15 2
Hg 1 30 3 1
Co 2A 50 5 3
V 2A 100 10 1
Ni 2A 200 20 6
Tl 2B 8 8 8
Au 2B 300 300 3
Pd 2B 100 10 1
Ir 2B 100 10 1
Os 2B 100 10 1
Rh 2B 100 10 1
Ru 2B 100 10 1
Se 2B 150 80 130
Ag 2B 150 15 7
Pt 2B 100 10 1
Li 3 550 250 25
Sb 3 1200 90 20
Ba 3 1400 700 300
Mo 3 3000 1500 10
Cu 3 3000 300 30
Sn 3 6000 600 60
Cr 3 11000 1100 3"""


class RegulatoryBasis(unittest.TestCase):
    def test_source_registry_and_export(self):
        self.assertEqual(len(SOURCES), len({s.key for s in SOURCES}))
        self.assertEqual(set(TOPICS), {t for s in SOURCES for t in s.topics.split()})
        self.assertEqual({s.key for s in SOURCES if s.status == 'draft'}, {'M4Q-DRAFT','Q1-DRAFT'})
        for s in SOURCES:
            url = urlsplit(s.url)
            self.assertEqual(url.scheme, 'https')
            self.assertIn(url.hostname, {'www.law.go.kr','www.mfds.go.kr','www.fda.gov','www.ecfr.gov','ich.org','database.ich.org'})
            self.assertTrue(s.edition and s.section and s.en and s.ko)
            self.assertTrue(('Draft' in s.edition) == (s.status == 'draft'))
        for lang in ('ko', 'en'):
            rows = list(csv.DictReader(StringIO(source_csv(lang).decode('utf-8-sig'))))
            self.assertEqual([r['url'] for r in rows], [s.url for s in SOURCES])
            self.assertTrue(all(r['reviewed'] == REVIEWED for r in rows))
        memo = reference_memo()
        self.assertNotIn('M4Q(R2)', memo)
        self.assertNotIn('Q1-DRAFT', memo)
        self.assertIn('Q3D(R2)', memo)
        self.assertIn('제2026-74호', memo)

    def test_body_is_not_a_heading_or_an_unrelated_prefix(self):
        def section(code, kind):
            return dict(kind=kind, code=code, document_name="Synthetic", location="p. 42")
        items = [section('3.2.P.5.3', 'content'), section('3.2.P.50', 'content'),
                 section('3.2.S.4', 'toc'), section('3.2.P.5', 'heading')]
        self.assertEqual(list(body_locations('method', items)), [('3.2.P.5.3','Synthetic','p. 42')])
        self.assertFalse(list(body_locations('clinical', items)))

    def test_q3d_all_route_pdes_and_classification(self):
        items = [r.split() for r in PDE.splitlines()]
        self.assertEqual(len(items), 24)
        for i, route in enumerate(('Oral','Parenteral','Inhalation')):
            frame = elemental_scope_frame('full24',route).set_index("Element")
            self.assertEqual(len(frame),24)
            for symbol, group, *pdes in items:
                self.assertEqual(frame.loc[symbol, 'ICH Q3D class'], 'Class '+group)
                self.assertEqual(frame.loc[symbol, 'Route PDE entered (ug/day)'], int(pdes[i]), (symbol, route))

    def test_q3d_missing_or_changed_evidence_cannot_pass(self):
        with self.assertRaises(ValueError):
            elemental_scope_frame('core7','Unknown')
        with self.assertRaises(ValueError):
            _route_pde({'Oral PDE (ug/day)': 15},'Parenteral')
        f = apply_q3d_pde_limits(elemental_scope_frame('core7','Inhalation'), 2.5).set_index('Element', drop=False)
        self.assertEqual(_element_gate(f.loc['Cd']), 'Screen only')
        self.assertEqual(_element_gate(f.loc['Pd']), 'N/A')
        f.loc['Pd','Intentionally added'] = True
        f.loc['Cr','Include'] = False
        f.loc['Li','Route PDE entered (ug/day)'] = 550
        f.loc['Co','LOQ / target (%)'] = 0
        f.loc['V','Precision RSD (%)'] = float('inf')
        for item in ['Cr','Li','Co','Pd','V']:
            self.assertEqual(_element_gate(f.loc[item]), 'Review', item)
        self.assertEqual(_element_gate(apply_q3d_pde_limits(f,0).loc['Cd']), 'Review')

    def test_q3a_and_q3b_boundaries(self):
        # Attachment 1 examples at each break or near either side.
        for calculate, rows in [
            (q3a_threshold_frame, [(50,.05,.1,.15), (1000,.05,.1,.1), (2000,.05,.05,.05),
                                   (2001,.03,.05,.05)]),
            (q3b_threshold_frame, [(.25,.1,1,1),(.8,.1,.625,1), (1,.1,.5,1), (5,.1,.4,1),
                                   (9,.1,2/9,5/9),(10,.1,.2,.5), (11,.1,.2,.5),
                                   (50,.1,.2,.4),(100,.1,.2,.2), (101,.1,.2,.2),
                                   (1000,.1,.2,.2), (1001,.05,200/1001,.2),
                                   (1800,.05,200/1800,300/1800), (2000,.05,.1,.15),(2001,.05,.1,.15)])]:
            for dose, report, identify, qualify in rows:
                f = calculate(dose, 0, .5)
                self.assertEqual(list(f['Threshold']), ['Reporting','Identification','Qualification'])
                for i, value in enumerate((report,identify,qualify)):
                    self.assertAlmostEqual(f.iloc[i]['Limit (%)'], value)
                    self.assertAlmostEqual(f.iloc[i]['Method concentration (ug/mL)'], 5*value)
                self.assertEqual(set(f['Gate']), {'Info'})
            for invalid in (0,-1,float('nan'),float('inf')):
                with self.assertRaises(ValueError):
                    calculate(invalid, 0, 1)
                with self.assertRaises(ValueError):
                    calculate(50, 0, invalid)
            f = calculate(50, 500, .5)
            self.assertEqual(f.iloc[-1]['Threshold'], 'Product-specific PDE/TDI')
            self.assertEqual(f.iloc[-1]['Limit (%)'], 1.0)

    def test_ql_must_be_compared_to_reporting(self):
        for value, source, expected in [(.1,'p.3','within'),(.08,'p.3','within'),(.11,'p.3','above'),
                                        (.11,'  ','pending'), (0,'p.3','pending'), (None,'p.3','pending')]:
            self.assertEqual(compare_impurity_ql(value,.1,source),expected)

    def test_reference_controls_in_both_languages(self):
        for lang in ('ko','en'):
            p = AppTest.from_string(f"from regulatory_basis import render_basis\nrender_basis('{lang}', 'test', 'method')")
            p.run(timeout=60)
            p.toggle(key='basis_open_test').set_value(True).run(timeout=60)
            self.assertFalse(p.exception)
            p.selectbox(key='basis_region_test').set_value('MFDS').run(timeout=60)
            p.selectbox(key='basis_topic_test_method').set_value('clinical').run(timeout=60)
            self.assertFalse(p.exception)
            content = ' '.join(x.value for x in p.markdown)
            self.assertIn("제2025-53호", content)
            self.assertIn("E6(R3)", content)
            self.assertNotIn("312.23", content)
            self.assertEqual(len(p.get("download_button")),1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
