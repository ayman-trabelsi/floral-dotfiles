"""Language, keyboard, time zone and clock read from the Arch install (desktop/region.py)."""
import json
import os
from pathlib import Path
import tempfile
import unittest

import region

KNOWN = {'us', 'fr', 'de', 'gb', 'ch', 'ara'}
EMPTY_LOCALECTL = 'System Locale: LANG=fr_FR.UTF-8\n    VC Keymap: fr-latin1\n   X11 Layout: n/a\n'


class Machine:
    def __init__(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.etc = self.root / 'etc'
        self.config = self.root / 'home/.config'
        self.etc.mkdir()
        self.config.mkdir(parents=True)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def close(self):
        self.folder.cleanup()


class KeyboardTests(unittest.TestCase):
    def setUp(self):
        self.machine = Machine()
        self.addCleanup(self.machine.close)

    def detect(self, localectl=''):
        return region.keyboard(self.machine.etc, localectl, KNOWN)

    def test_localectl_layout_variant_and_options_come_first(self):
        self.machine.write('etc/vconsole.conf', 'KEYMAP=de-latin1\n')
        found = self.detect('   X11 Layout: fr,us\n  X11 Variant: azerty,\n  X11 Options: grp:alt_shift_toggle\n')
        self.assertEqual((found['layout'], found['variant'], found['options'], found['source']),
                         ('fr,us', 'azerty,', 'grp:alt_shift_toggle', 'localectl'))

    def test_xorg_conf_is_read_when_localectl_has_none(self):
        self.machine.write('etc/X11/xorg.conf.d/00-keyboard.conf',
                           'Section "InputClass"\n  Option "XkbLayout" "ch"\n  Option "XkbVariant" "fr"\nEndSection\n')
        found = self.detect(EMPTY_LOCALECTL)
        self.assertEqual((found['layout'], found['variant']), ('ch', 'fr'))
        self.assertTrue(found['source'].endswith('00-keyboard.conf'))

    def test_vconsole_keymap_is_mapped_to_xkb(self):
        self.machine.write('etc/vconsole.conf', 'KEYMAP="fr-latin1"\nFONT=ter-132b\n')
        self.assertEqual(self.detect(EMPTY_LOCALECTL)['layout'], 'fr')
        self.machine.write('etc/vconsole.conf', 'KEYMAP=uk\n')
        self.assertEqual(self.detect()['layout'], 'gb')
        self.machine.write('etc/vconsole.conf', 'KEYMAP=fr-bepo\n')
        self.assertEqual((self.detect()['layout'], self.detect()['variant']), ('fr', 'bepo'))

    def test_vconsole_xkb_lines_win_over_the_keymap(self):
        self.machine.write('etc/vconsole.conf', 'KEYMAP=us\nXKBLAYOUT=de\nXKBVARIANT=nodeadkeys\n')
        self.assertEqual((self.detect()['layout'], self.detect()['variant']), ('de', 'nodeadkeys'))

    def test_unknown_keymaps_and_bad_values_give_nothing(self):
        self.machine.write('etc/vconsole.conf', 'KEYMAP=zz-weird\n')
        self.assertIsNone(self.detect())
        self.assertIsNone(self.detect('X11 Layout: fr;rm -rf\n'))


class LanguageAndClockTests(unittest.TestCase):
    def setUp(self):
        self.machine = Machine()
        self.addCleanup(self.machine.close)

    def test_locale_conf_and_time_zone(self):
        self.machine.write('etc/locale.conf', 'LANG=fr_FR.UTF-8\nLC_TIME=en_GB.UTF-8\n')
        os.symlink('/usr/share/zoneinfo/Europe/Paris', self.machine.etc / 'localtime')
        self.assertEqual(region.language(self.machine.etc, {}), ('fr_FR.UTF-8', 'en_GB.UTF-8'))
        self.assertEqual(region.timezone(self.machine.etc), 'Europe/Paris')

    def test_twelve_hour_comes_from_the_language(self):
        self.assertTrue(region.twelve_hour('en_US.UTF-8', '%r'))
        self.assertFalse(region.twelve_hour('fr_FR.UTF-8', '%T'))
        self.assertFalse(region.twelve_hour('en_GB.UTF-8', '%T'))
        # A locale that isn't generated answers with C's format: the short list decides.
        self.assertTrue(region.twelve_hour('en_US.UTF-8', '%H:%M:%S'))
        self.assertFalse(region.twelve_hour('de_DE.UTF-8', '%H:%M:%S'))

    def test_settings_choice_wins_over_the_language(self):
        detected = dict(clock='12')
        self.assertEqual(region.clock(self.machine.config, detected), '12')
        region.save_choice(self.machine.config, '24')
        self.assertEqual(region.clock(self.machine.config, detected), '24')
        self.assertEqual(region.lock_time_format(self.machine.config, detected), '%H:%M')
        region.save_choice(self.machine.config, '12')
        self.assertEqual(region.lock_time_format(self.machine.config, detected), '%-I:%M %p')
        with self.assertRaises(ValueError):
            region.save_choice(self.machine.config, 'never')

    def test_bar_clock_switches_only_the_time(self):
        bar = self.machine.config / 'waybar/config'
        bar.parent.mkdir()
        bar.write_text(json.dumps({'clock': {'format': '<b>{0:%H:%M}</b> {0:%a, %b %d}', 'interval': 5}}))
        self.assertTrue(region.bar_clock(self.machine.config, '12'))
        self.assertEqual(json.loads(bar.read_text())['clock']['format'], '<b>{0:%I:%M %p}</b> {0:%a, %b %d}')
        self.assertFalse(region.bar_clock(self.machine.config, '12'))
        self.assertTrue(region.bar_clock(self.machine.config, '24'))
        self.assertEqual(json.loads(bar.read_text())['clock']['format'], '<b>{0:%H:%M}</b> {0:%a, %b %d}')
        bar.write_text('{broken')
        self.assertFalse(region.bar_clock(self.machine.config, '12'))


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.machine = Machine()
        self.addCleanup(self.machine.close)
        self.found = dict(layout='fr', variant='', options='', source='/etc/vconsole.conf')

    def detected(self, **keyboard):
        return dict(keyboard=dict(self.found, **keyboard), language='fr_FR.UTF-8', lc_time='fr_FR.UTF-8',
                    timezone='Europe/Paris', clock='24')

    def test_installed_layout_fills_an_unset_keyboard(self):
        notes = region.apply(self.machine.config, self.detected(variant='oss'))
        self.assertIn('keyboard fr (oss)', notes)
        text = (self.machine.config / 'hypr/custom/input.lua').read_text()
        self.assertIn('kb_layout = "fr", kb_variant = "oss"', text)
        self.assertEqual(region.apply(self.machine.config, self.detected()), [])  # once only

    def test_a_layout_chosen_in_settings_or_custom_input_is_kept(self):
        self.machine.write('home/.config/hypr/settings/desktop.json', json.dumps({'input.kb_layout': 'us'}))
        self.assertEqual(region.apply(self.machine.config, self.detected()), [])
        (self.machine.config / 'hypr/settings/desktop.json').unlink()
        custom = self.machine.write('home/.config/hypr/custom/input.lua', 'hl.config({ input = { kb_layout = "de" } })\n')
        self.assertEqual(region.apply(self.machine.config, self.detected()), [])
        self.assertIn('"de"', custom.read_text())

    def test_other_custom_input_lines_are_kept(self):
        custom = self.machine.write('home/.config/hypr/custom/input.lua', 'hl.config({ input = { sensitivity = 0.2 } })\n')
        region.apply(self.machine.config, self.detected())
        text = custom.read_text()
        self.assertTrue(text.startswith('hl.config({ input = { sensitivity = 0.2 } })\n\n'))
        self.assertIn('kb_layout = "fr"', text)


class FolderTests(unittest.TestCase):
    def setUp(self):
        self.machine = Machine()
        self.addCleanup(self.machine.close)
        self.home = self.machine.config.parent
        self.machine.write('home/.config/user-dirs.dirs', 'XDG_DOWNLOAD_DIR="$HOME/Downloads"\nXDG_PROJECTS_DIR="$HOME/Projects"\n')
        self.calls = []

    def fake_update(self, *args, env=None):
        self.calls.append(args)
        (self.machine.config / 'user-dirs.dirs').write_text('XDG_DOWNLOAD_DIR="$HOME/Téléchargements"\n')
        return ''

    def localize(self, lang):
        return region.localize_folders(self.machine.config, self.home, lang, run=self.fake_update, which=lambda _: '/usr/bin/x')

    def test_new_install_in_another_language_gets_its_folder_names(self):
        self.assertTrue(self.localize('fr_FR.UTF-8'))
        self.assertEqual(self.calls, [('xdg-user-dirs-update', '--force')])
        names = region.folder_names(self.machine.config, self.home)
        self.assertEqual(names, {'DOWNLOAD': '~/Téléchargements', 'PROJECTS': '~/Projects'})

    def test_english_or_existing_folders_are_left_alone(self):
        self.assertFalse(self.localize('en_US.UTF-8'))
        self.assertFalse(self.localize('C.UTF-8'))
        (self.home / 'Downloads').mkdir()
        self.assertFalse(self.localize('fr_FR.UTF-8'))
        self.assertEqual(self.calls, [])



class WaypaperLanguageTests(unittest.TestCase):
    def test_follows_a_supported_language_once(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'waypaper/config.ini'
            path.parent.mkdir()
            path.write_text('[Settings]\nlanguage = en\nfolder = ~/Pictures\n')
            self.assertFalse(region.waypaper_language(root, 'en_US.UTF-8'))
            self.assertFalse(region.waypaper_language(root, 'ar_TN.UTF-8'))
            self.assertTrue(region.waypaper_language(root, 'fr_FR.UTF-8'))
            self.assertIn('language = fr', path.read_text())
            self.assertFalse(region.waypaper_language(root, 'de_DE.UTF-8'))  # your choice now stays
            self.assertFalse(region.waypaper_language(Path(root) / 'none', 'fr_FR.UTF-8'))


if __name__ == '__main__':
    unittest.main()
