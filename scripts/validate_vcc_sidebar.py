"""Shared sidebar navigation and public developer settings; no external requests."""
from copy import deepcopy
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from feedback import DEFAULT_FEEDBACK_FORM_URL
import vcc_sidebar

APP = Path(__file__).resolve().parents[1] / 'streamlit_app.py'


def clean(page):
    page.run(timeout=45)
    assert not page.exception, [error.message for error in page.exception]
    return page


def open_page(route='landing', lang='ko'):
    page = AppTest.from_file(str(APP), default_timeout=45)
    page.query_params['lang'] = lang
    if route != 'landing':
        page.query_params.update({'enter': '1', 'page': route})
    return clean(page)


def links(block):
    return [(item.proto.label, item.proto.url) for item in block.get('link_button')]


def markup(block):
    return '\n'.join(item.proto.body for item in block.get('html'))


def replay_state(page):
    """Compare all persisted state except the animation counter and click trigger."""
    return deepcopy({key: value for key, value in page.session_state._state.filtered_state.items()
                     if key not in {'vcc_landing_replay_token', 'landing_replay_button'}})


class SidebarChecks(unittest.TestCase):
    def setUp(self):
        # Stable public responder URL; tests inspect it without opening it.
        self.feedback_setting = patch.dict(os.environ, {'FEEDBACK_FORM_URL': DEFAULT_FEEDBACK_FORM_URL})
        self.feedback_setting.start()
        self.addCleanup(self.feedback_setting.stop)

    def test_shared_controls_are_visible_once_on_landing_ctd_and_studio_in_both_languages(self):
        for route in ('landing', 'ctd', 'studio'):
            for lang in ('ko', 'en'):
                with self.subTest(route=route, lang=lang):
                    page = open_page(route, lang)
                    sidebar_links = links(page.sidebar)
                    self.assertEqual(sum(url == DEFAULT_FEEDBACK_FORM_URL for _, url in sidebar_links), 1)
                    self.assertEqual(sum(url == vcc_sidebar.DEVELOPER_PROFILE_URL for _, url in sidebar_links), 1)
                    self.assertIn('vcc-developer', markup(page.sidebar))
                    self.assertIn('개발자 정보' if lang == 'ko' else 'Developer information', markup(page.sidebar))
                    self.assertEqual(sum(item.key == 'language_choice' for item in page.radio), 1)
                    self.assertEqual(sum(item.key == 'language_choice' for item in page.sidebar.radio), 1)
                    self.assertEqual(sum(item.key == 'vcc_motion' for item in page.sidebar.toggle), 1)
                    for expander in page.sidebar.expander:
                        urls = [url for _, url in links(expander)]
                        self.assertNotIn(DEFAULT_FEEDBACK_FORM_URL, urls)
                        self.assertNotIn(vcc_sidebar.DEVELOPER_PROFILE_URL, urls)
                        self.assertNotIn('class="vcc-developer"', markup(expander))

    def test_native_home_navigation_retains_language_and_motion_in_ctd_and_studio(self):
        page = open_page()
        page.radio(key='language_choice').set_value('en'); clean(page)
        page.toggle(key='vcc_motion').set_value(False); clean(page)
        for key, route in (('landing_ctd_button', 'ctd'), ('landing_studio_button', 'studio')):
            page.button(key=key).click(); clean(page)
            # AppTest can expose one query value as a string or a one-item list.
            value = page.query_params['page']
            self.assertEqual(value if isinstance(value, list) else [value], [route])
            self.assertEqual(page.radio(key='language_choice').value, 'en')
            self.assertFalse(page.toggle(key='vcc_motion').value)
            self.assertIn(('Send feedback', DEFAULT_FEEDBACK_FORM_URL), links(page.sidebar))
            page.button(key='workspace_home').click(); clean(page)
            self.assertEqual(page.radio(key='language_choice').value, 'en')
            self.assertFalse(page.toggle(key='vcc_motion').value)
            self.assertIsNotNone(page.button(key='landing_replay_button'))

    def test_studio_shell_does_not_initialize_example_profile_or_workbench_frames(self):
        for lang in ('ko', 'en'):
            with self.subTest(lang=lang):
                page = open_page('studio', lang)
                self.assertNotIn('intake_df', page.session_state)
                self.assertFalse(any(item.key == 'profile_product' for item in page.text_input))
                self.assertIn('vcc-developer', markup(page.sidebar))

    def test_replay_changes_only_animation_counter_and_preserves_review_state(self):
        page = open_page()
        # Synthetic sentinel represents saved work; no user files are loaded.
        page.session_state['vcc_review_preservation_probe'] = {'documents': [{'id': 'synthetic-only'}], 'notes': ['retain']}
        before = replay_state(page)
        initial = page.session_state._state.filtered_state.get('vcc_landing_replay_token', 0)
        page.button(key='landing_replay_button').click(); clean(page)
        self.assertEqual(page.session_state['vcc_landing_replay_token'], initial + 1)
        self.assertEqual(replay_state(page), before)
        self.assertNotIn('intake_df', page.session_state)

    def test_motion_off_disables_replay_and_reenable_does_not_change_counter(self):
        page = open_page()
        page.button(key='landing_replay_button').click(); clean(page)
        counter = page.session_state['vcc_landing_replay_token']
        page.toggle(key='vcc_motion').set_value(False); clean(page)
        self.assertTrue(page.button(key='landing_replay_button').proto.disabled)
        self.assertFalse(page.session_state['vcc_motion_preference'])
        self.assertIn('vcc-nora--still', markup(page))
        self.assertEqual(page.session_state['vcc_landing_replay_token'], counter)
        page.toggle(key='vcc_motion').set_value(True); clean(page)
        self.assertFalse(page.button(key='landing_replay_button').proto.disabled)
        self.assertEqual(page.session_state['vcc_landing_replay_token'], counter)

    def test_optional_developer_settings_escape_markup_and_validate_email(self):
        for email, expected in (('invalid<script>@contact', ''), ('reviewer@example.com', 'reviewer@example.com')):
            with self.subTest(email=email), patch.dict(os.environ, {
                'VCC_DEVELOPER_NAME': '<script>alert("x")</script>',
                'VCC_DEVELOPER_ORG': '<b>Team & Quality</b>',
                'VCC_DEVELOPER_EMAIL': email,
            }), patch.object(vcc_sidebar.st, 'secrets', {}):
                info = vcc_sidebar.developer_info()
                self.assertEqual(info['email'], expected)
                html = vcc_sidebar.developer_card_html(info, 'en')
                self.assertIn('&lt;script&gt;', html)
                self.assertIn('&lt;b&gt;Team &amp; Quality&lt;/b&gt;', html)
                self.assertNotIn('<script>', html)
                self.assertNotIn('<b>', html)
                self.assertNotIn('invalid<script>', html)
                if expected: self.assertIn(expected, html)

    def test_default_developer_identity_displays_user_supplied_public_contact(self):
        with patch.dict(os.environ, {'VCC_DEVELOPER_NAME': '', 'VCC_DEVELOPER_ORG': '', 'VCC_DEVELOPER_EMAIL': ''}), \
                patch.object(vcc_sidebar.st, 'secrets', {}):
            info = vcc_sidebar.developer_info()
            self.assertEqual(info['name'], 'Young Lee')
            self.assertEqual(info['organization'], 'Founder in ToxiGuard-Platform Noea')
            self.assertEqual(info['email'], 'lyn0109@gmail.com')
            self.assertEqual(info['profile_url'], 'https://github.com/lyn0109-Toxi')
            self.assertEqual(info['project_url'], 'https://github.com/lyn0109-Toxi/ToxiGuard-VCC')


if __name__ == '__main__':
    unittest.main(verbosity=2)
