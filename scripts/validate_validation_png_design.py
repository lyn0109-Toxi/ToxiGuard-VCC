"""Check deployable PNG artwork and its data-free validation shell."""
import base64
from copy import deepcopy
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from validation_design import ATLAS, POSITIONS, design_style, icon_html, workbook_header_html, upload_intro_html


class ValidationPNGDesign(unittest.TestCase):
    def test_png_asset_is_real_rgba_with_six_equal_cells(self):
        blob = ATLAS.read_bytes()
        self.assertEqual(blob[:8], b'\x89PNG\r\n\x1a\n')
        width, height, depth, colour = struct.unpack('>IIBB', blob[16:26])
        self.assertEqual((width, height, depth, colour), (1536, 1024, 8, 6))
        self.assertLess(len(blob), 3_000_000)
        self.assertEqual(len(POSITIONS), 6)

    def test_one_embedded_png_matches_the_original_bytes(self):
        style = design_style()
        self.assertEqual(style.count('data:image/png;base64,'), 1)
        encoded = re.search(r'data:image/png;base64,([A-Za-z0-9+/=]+)', style).group(1)
        self.assertEqual(base64.b64decode(encoded, validate=True), ATLAS.read_bytes())
        self.assertNotIn('https://', style)

    def test_icons_are_decorative_and_do_not_repeat_the_image_payload(self):
        output = ''.join(icon_html(key) for key in POSITIONS)
        self.assertEqual(output.count('aria-hidden="true"'), 6)
        self.assertNotIn('data:image/', output)
        self.assertEqual(icon_html('<script>'), '')
        self.assertIn('--vpng-size:128px', icon_html('accuracy', 200))

    def test_header_uses_only_imported_sheet_count_and_escaped_filename(self):
        review = {'source': {'filename': '<unsafe>.xlsx'}, 'sheets': [{'name': 'A'}, {'name': 'B'}]}
        before = deepcopy(review)
        output = workbook_header_html(review)
        self.assertIn('&lt;unsafe&gt;.xlsx', output)
        self.assertNotIn('<unsafe>', output)
        self.assertIn('2 / 2', re.sub(r'<[^>]*>', '', output))
        self.assertEqual(review, before)
        self.assertNotIn('Pass', output)

    def test_header_distinguishes_connected_and_received_worksheets(self):
        review = {'sheets':[{'name':'A'}, {'name':'B'}],
                  'source_sheets':[{'name':'Summary'}, {'name':'A'}, {'name':'B'}], 'series_count':4}
        output = re.sub(r'<[^>]*>', '', workbook_header_html(review, 'en'))
        self.assertIn('2 / 3', output)
        self.assertIn('worksheets connected', output)
        self.assertIn('4 regression sets', output)
        self.assertNotIn('Approved', output)

    def test_empty_intro_has_no_example_results_or_acceptance_state(self):
        for language in ('ko', 'en'):
            output = upload_intro_html(language, animate=False)
            self.assertIn('data-animate="false"', output)
            self.assertNotIn('<b>', output)
            self.assertNotIn('Approved', output)
            self.assertIn('vcd-route', output)

    def test_motion_can_be_disabled_without_hiding_the_artwork(self):
        style = design_style()
        self.assertIn('prefers-reduced-motion:reduce', style)
        self.assertIn('[data-animate=false]', style)
        self.assertNotIn('infinite', style)
        output = workbook_header_html({'sheets': []}, animate=False)
        self.assertIn('vpng-icon', output)
        self.assertIn('data-animate="false"', output)


if __name__ == '__main__':
    unittest.main(verbosity=2)
