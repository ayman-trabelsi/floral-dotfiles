import os
from pathlib import Path
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

import compress
import migrate
import thunar_actions


class CompressTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def names(self, archive):
        with zipfile.ZipFile(archive) as stream:
            return sorted(stream.namelist())

    def test_a_folder_becomes_a_zip_next_to_it(self):
        photos = self.root / 'Photos'
        (photos / 'trip').mkdir(parents=True)
        (photos / 'a.txt').write_text('a')
        (photos / 'trip/b.txt').write_text('b')
        target = compress.compress([photos])
        self.assertEqual(target, self.root / 'Photos.zip')
        self.assertEqual(self.names(target), ['Photos/', 'Photos/a.txt', 'Photos/trip/', 'Photos/trip/b.txt'])
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.startswith('.')], [])

    def test_a_file_drops_its_extension_and_nothing_is_replaced(self):
        (self.root / 'report.pdf').write_text('pdf')
        (self.root / 'report.zip').write_text('mine')
        target = compress.compress([self.root / 'report.pdf'])
        self.assertEqual(target.name, 'report (2).zip')
        self.assertEqual((self.root / 'report.zip').read_text(), 'mine')
        self.assertEqual(self.names(target), ['report.pdf'])

    def test_several_items_go_into_one_archive(self):
        (self.root / 'one').write_text('1')
        (self.root / 'two').mkdir()
        target = compress.compress([self.root / 'one', self.root / 'two'])
        self.assertEqual(target.name, 'Archive.zip')
        self.assertEqual(self.names(target), ['one', 'two/'])

    def test_linked_folders_are_not_followed(self):
        folder = self.root / 'f'
        folder.mkdir()
        (folder / 'loop').symlink_to(folder)
        (folder / 'gone').symlink_to(self.root / 'missing')
        self.assertEqual(self.names(compress.compress([folder])), ['f/'])

    def test_a_missing_item_fails_without_leaving_files(self):
        with self.assertRaises(FileNotFoundError):
            compress.compress([self.root / 'nope'])
        self.assertEqual(list(self.root.iterdir()), [])


class ThunarActionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.uca = self.root / 'Thunar/uca.xml'

    def test_new_file_keeps_thunars_defaults_and_adds_compress_once(self):
        system = self.root / 'system-uca.xml'
        system.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<actions>\n<action><name>Open Terminal Here</name>'
                          '<unique-id>1</unique-id></action>\n</actions>\n')
        self.assertTrue(thunar_actions.add(self.root, system))
        self.assertFalse(thunar_actions.add(self.root, system))
        actions = ElementTree.parse(self.uca).getroot()
        self.assertEqual([a.findtext('name') for a in actions], ['Open Terminal Here', 'Compress'])
        compress_action = actions[1]
        self.assertIn(str(self.root / 'desktop/compress.py'), compress_action.findtext('command'))
        self.assertTrue(compress_action.findtext('command').endswith(' %F'))
        self.assertIsNotNone(compress_action.find('directories'))
        self.assertIsNotNone(compress_action.find('other-files'))

    def test_own_actions_stay_and_a_strange_file_is_left_alone(self):
        self.uca.parent.mkdir()
        self.uca.write_text('<actions>\n<action><name>Mine</name></action>\n</actions>\n')
        thunar_actions.add(self.root, self.root / 'none')
        names = [a.findtext('name') for a in ElementTree.parse(self.uca).getroot()]
        self.assertEqual(names, ['Mine', 'Compress'])
        self.uca.write_text('not xml')
        self.assertFalse(thunar_actions.add(self.root, self.root / 'none'))
        self.assertEqual(self.uca.read_text(), 'not xml')

    def test_missing_system_file_gives_a_valid_menu(self):
        thunar_actions.add(self.root, self.root / 'none')
        self.assertEqual([a.findtext('name') for a in ElementTree.parse(self.uca).getroot()], ['Compress'])

    def test_migration_33_adds_it(self):
        self.assertIn((33, migrate.compress_in_files), migrate.MIGRATIONS)
        migrate.compress_in_files(self.root)
        self.assertIn('floral-compress', self.uca.read_text())


if __name__ == '__main__':
    unittest.main()
