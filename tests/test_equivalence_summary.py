"""Evidence-category summary must never invent an equivalence decision."""
from copy import deepcopy
import unittest

from ctd_outcomes_ui import outcomes_summary_html


class EquivalenceSummaryTests(unittest.TestCase):
    def check_card(self, statements, be=None, factors=None, language='en'):
        data = {'equivalence': {'statements':statements, 'bioequivalence':be or [], 'similarity_factors':factors or []}}
        before = deepcopy(data)
        html = outcomes_summary_html(data,language)
        self.assertEqual(data,before)
        card = html.split('<article class="ctdo-card"')[2].split('</article>',1)[0]
        for phrase in ('Source states equivalence', 'Source states non-equivalence',
                       '문서상 동등·유사', '문서상 비동등·비유사', 'Mixed source conclusions', '문서 결론 혼재'):
            self.assertNotIn(phrase,card)
        return card

    def test_separate_categories_in_both_languages(self):
        for lang in ('en','ko'):
            with self.subTest(lang=lang):
                card=self.check_card([{'category':'dissolution','reported_conclusion':'positive'}],language=lang)
                self.assertIn('용출 서술 1 · 생동 서술 0' if lang=='ko' else 'Dissolution statements 1 · BE statements 0',card)
                self.assertIn('원문 검토' if lang=='ko' else 'review',card)
                self.assertIn('자동 분류, 원문 확인' if lang=='ko' else 'automated grouping; verify source',card)
                card=self.check_card([{'category':'bioequivalence','reported_conclusion':'negative'}],language=lang)
                self.assertIn('용출 서술 0 · 생동 서술 1' if lang=='ko' else 'Dissolution statements 0 · BE statements 1',card)

    def test_conflicting_unclear_future_and_unclassified_are_only_counted(self):
        statements=[{'category':'dissolution','reported_conclusion':'positive'},
                    {'category':'bioequivalence','reported_conclusion':'negative'},
                    {'category':'bioequivalence','reported_conclusion':'unclear'},
                    {'reported_conclusion':'unclear'}]
        card=self.check_card(statements)
        self.assertIn('4 source statements · review',card)
        self.assertIn('Dissolution statements 1 · BE statements 2 · unclassified 1',card)

    def test_ocr_and_numeric_evidence_remain_distinct(self):
        statements=[{'category':'dissolution','reported_conclusion':'positive','source_ref':{'ocr':True}}]
        card=self.check_card(statements,be=[{}],factors=[{'raw_value':'67.2'}])
        self.assertIn('BE intervals 1 · dissolution f₂ 1',card)
        self.assertIn('OCR source verification required',card)
        card=self.check_card([],factors=[{'raw_value':'67.2'}])
        self.assertIn('f₂ 67.2',card)
        self.assertIn('Source-reported results · review',card)
        self.assertIn('Evidence not identified',self.check_card([]))

    def test_single_source_factor_text_is_escaped(self):
        attack='<img src=x onerror=alert(1)>'
        card=self.check_card([],factors=[{'raw_value':attack}])
        self.assertIn('&lt;img',card)
        self.assertNotIn(attack,card)


if __name__=='__main__':
    unittest.main()
