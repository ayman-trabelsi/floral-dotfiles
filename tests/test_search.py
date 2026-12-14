import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from settings_search import find_settings
from navigation import SettingsNavigation
from gi.repository import Gdk


class SearchTests(unittest.TestCase):
    def test_empty_queries_show_no_results(self):
        self.assertEqual(find_settings('  '), [])

    def test_aliases_find_controls_across_pages(self):
        for query, page, title in [('brightness', 'Power & battery', 'Screen brightness'),
                                   ('wallpaper', 'Appearance', 'Desktop image'),
                                   ('speaker', 'Sound', 'Output volume'),
                                   ('wifi', 'Wi-Fi & network', 'Wi-Fi')]:
            with self.subTest(query=query):
                self.assertIn((page, title), find_settings(query))

    def test_matching_is_case_insensitive_and_accepts_multiple_words(self):
        self.assertIn(('Sound', 'Mute microphone'), find_settings('SOUND microphone'))
        self.assertEqual(find_settings('wallpaper microphone'), [])

    def test_repeated_query_keeps_existing_result_widgets_and_focus(self):
        pane = SimpleNamespace(search=Mock(), results=Mock(), last_query='sound')
        pane.search.get_text.return_value = 'sound'
        SettingsNavigation.search_changed(pane)
        pane.results.get_children.assert_not_called()

    def test_sidebar_arrows_wrap_and_activate_the_focused_page(self):
        first, last = Mock(), Mock()
        pane = SimpleNamespace(nav={'Wi-Fi & network': first, 'Sound': last})
        event = SimpleNamespace(keyval=Gdk.KEY_Up)
        self.assertTrue(SettingsNavigation.nav_key(pane, first, event))
        last.grab_focus.assert_called_once()
        last.clicked.assert_called_once()

    def test_unknown_query_has_no_results(self):
        self.assertEqual(find_settings('no-such-preference-123'), [])

    def test_escape_clears_query_before_closing_window(self):
        pane = SimpleNamespace(search=Mock(), window=Mock(), nav={'Sound': Mock()}, page='Sound', search_changed=Mock())
        pane.search.get_text.return_value = 'volume'
        pane.escape_search = lambda: SettingsNavigation.escape_search(pane)
        event = SimpleNamespace(keyval=Gdk.KEY_Escape, state=0)
        self.assertTrue(SettingsNavigation.on_key(pane, None, event))
        pane.search.set_text.assert_called_once_with('')
        pane.window.close.assert_not_called()
        pane.search.get_text.return_value = ''
        SettingsNavigation.on_key(pane, None, event)
        pane.window.close.assert_called_once()

    def test_ctrl_f_focuses_search_without_reloading_page(self):
        pane = SimpleNamespace(search=Mock())
        event = SimpleNamespace(keyval=Gdk.KEY_f, state=Gdk.ModifierType.CONTROL_MASK)
        self.assertTrue(SettingsNavigation.on_key(pane, None, event))
        pane.search.grab_focus.assert_called_once()
        pane.search.select_region.assert_called_once_with(0, -1)


if __name__ == '__main__':
    unittest.main()
