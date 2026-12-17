import re
import unittest
from pathlib import Path

from catalog import ROW_ICONS
import widget_state

SETTINGS = Path(__file__).resolve().parents[1] / 'dotfiles/.config/hypr/settings'


class SettingsRowIconTests(unittest.TestCase):
    def test_every_settings_row_has_an_icon(self):
        """A row whose title is missing from ROW_ICONS shows an empty circle."""
        titles = set(widget_state.TITLES.values())
        for path in SETTINGS.glob('*.py'):
            titles |= set(re.findall(r"self\.(?:row|toggle)\(\s*'([^']+)'", path.read_text()))
        self.assertEqual(sorted(t for t in titles if t not in ROW_ICONS), [])


if __name__ == '__main__':
    unittest.main()
