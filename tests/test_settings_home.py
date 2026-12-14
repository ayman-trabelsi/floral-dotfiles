import unittest

from catalog import GROUPS, PAGES, GROUP_OF, resolve

try:
    import home_page
except (ImportError, ValueError):  # GTK 3 bindings are missing on this machine
    home_page = None


class SettingsHomeTests(unittest.TestCase):
    def test_home_opens_first_without_a_group_heading(self):
        self.assertEqual(PAGES[0], 'Home')
        self.assertEqual(GROUPS[0][0], '')
        self.assertEqual(GROUP_OF['Home'], '')
        self.assertEqual(resolve('Overview'), 'Home')

    def test_floral_settings_accepts_every_page(self):
        import re
        from pathlib import Path
        cli = (Path(__file__).resolve().parents[1] / 'dotfiles/.config/desktop/floral').read_text()
        listed = re.search(r'^PAGES = \(([^)]*)\)', cli, re.M | re.S)[1]
        self.assertEqual(tuple(re.findall(r"'([^']+)'", listed)), PAGES)

    @unittest.skipIf(home_page is None, 'needs GTK 3')
    def test_greeting_follows_the_hour(self):
        self.assertEqual(home_page.greeting(8), 'Good morning')
        self.assertEqual(home_page.greeting(14), 'Good afternoon')
        self.assertEqual(home_page.greeting(23), 'Good evening')
        self.assertEqual(home_page.greeting(3), 'Good evening')


if __name__ == '__main__':
    unittest.main()
