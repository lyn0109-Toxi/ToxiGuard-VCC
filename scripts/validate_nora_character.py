"""Static asset identity and safe, reduced-motion-aware companion rendering."""
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nora_character import NORA_STYLE, nora_companion_html, nora_status_html


class Tags(HTMLParser):
    def __init__(self): super().__init__(); self.tags=[]
    def handle_starttag(self,tag,attrs): self.tags.append((tag,dict(attrs)))


class NoraChecks(unittest.TestCase):
    def test_assets_match_the_unmodified_nora_workspace_manifest(self):
        folder=Path(__file__).resolve().parents[1]/'assets/nora'
        manifest=json.loads((folder/'provenance.json').read_text())
        self.assertTrue(manifest['reused_without_image_modification'])
        self.assertEqual(len(manifest['assets']),5)
        for item in manifest['assets']:
            data=(folder/item['name']).read_bytes()
            self.assertEqual(len(data),item['bytes']);self.assertEqual(sha256(data).hexdigest(),item['sha256'])
            self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'))

    def test_all_states_and_both_languages_have_local_character_and_context(self):
        for lang in ['ko','en']:
            for state in ['idle','reading','review','ready']:
                body=nora_status_html(lang,state)
                parser=Tags();parser.feed(body)
                image=next(attrs for tag,attrs in parser.tags if tag=='img')
                self.assertTrue(image['src'].startswith('data:image/png;base64,'))
                self.assertEqual(image['alt'],'NORA')
                self.assertIn('data-state="'+state+'"',body)
                self.assertIn('vcc-nora--status',body)

    def test_large_greeting_uses_existing_six_frame_atlas_without_dom_ids(self):
        body=nora_companion_html();parser=Tags();parser.feed(body)
        self.assertIn('class="vcc-nora__greeting"',body)
        self.assertTrue(all('id' not in attrs for _,attrs in parser.tags))
        self.assertIn('background-size:300% 200%',body)
        self.assertIn('1.65s steps(1,end) .4s 2 both',body)

    def test_explicit_motion_off_keeps_character_visible_and_removes_sprite_motion(self):
        body=nora_companion_html(animate=False);parser=Tags();parser.feed(body)
        self.assertIn('vcc-nora--still',body)
        self.assertTrue(any(tag=='img' for tag,_ in parser.tags))
        self.assertNotIn('class="vcc-nora__greeting"',body)
        self.assertIn('prefers-reduced-motion:reduce',NORA_STYLE)
        self.assertNotIn('infinite',NORA_STYLE)

    def test_user_caption_is_escaped_and_state_injection_falls_back(self):
        body=nora_companion_html(state='ready" onload="bad',caption='<script>alert("x")</script>')
        self.assertIn('data-state="idle"',body)
        self.assertNotIn('<script>',body)
        self.assertNotIn('onload=',body)
        self.assertIn('&lt;script&gt;',body)

    def test_ready_is_an_exploration_state_and_not_a_regulatory_verdict(self):
        body=nora_status_html('ko','ready')
        self.assertIn('자료 탐색',body)
        for word in ['적합','승인','합격','검증 완료','Ready/Verified']:
            self.assertNotIn(word,body)
        parser=Tags();parser.feed(body)
        self.assertFalse(any(tag in ['script','iframe'] for tag,_ in parser.tags))


if __name__=='__main__':unittest.main(verbosity=2)
