import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from recovery import archive_config, snapshots, verify_bundle, recovery_instructions


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='floral-recovery-test-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / 'home/.config'
        self.root.mkdir(parents=True)
        (self.root / 'hypr').mkdir()
        (self.root / 'hypr/local.lua').write_text('-- keep my rules\n')
        (self.root / 'dark-floral').mkdir()
        (self.root / 'dark-floral/design.json').write_text('{"panel_radius": 7}')
        self.bundle = self.base / 'point'
        self.bundle.mkdir()

    def test_config_archive_preserves_private_overrides_and_links(self):
        link = self.root / 'hypr/link'
        link.symlink_to('local.lua')
        archive_config(self.root, self.bundle / 'config.tar', ['hypr/local.lua', 'hypr/link'])
        with tarfile.open(self.bundle / 'config.tar') as archive:
            self.assertEqual(archive.extractfile('config/hypr/local.lua').read(), b'-- keep my rules\n')
            self.assertTrue(archive.getmember('config/hypr/link').issym())
            self.assertIn('config/dark-floral/design.json', archive.getnames())
        self.assertEqual((self.bundle / 'config.tar').stat().st_mode & 0o777, 0o600)

    def test_archive_rejects_paths_outside_the_checkout(self):
        with self.assertRaises(ValueError):
            archive_config(self.root, self.bundle / 'config.tar', ['../private'])

    def test_snapshot_scan_matches_comment_without_running_timeshift(self):
        folder = self.base / 'timeshift/snapshots/2026-12-02_10-00-00'
        folder.mkdir(parents=True)
        (folder / 'info.json').write_text(json.dumps({'comments': 'floral-test', 'sys-uuid': 'root-uuid'}))
        rows = snapshots(self.base)
        self.assertEqual(rows[0]['name'], folder.name)
        self.assertEqual(rows[0]['comments'], 'floral-test')

    def test_incomplete_recovery_point_is_not_verified(self):
        (self.bundle / 'manifest.json').write_text(json.dumps({'stage': 'preparing'}))
        errors = verify_bundle(self.bundle, self.base)
        self.assertTrue(errors)

    def test_recovery_instructions_are_data_not_an_executed_restore(self):
        manifest = {'snapshot': '2026-12-02_10-00-00', 'backup_uuid': '11111111-1111-4111-8111-111111111111',
                    'root_uuid': '22222222-2222-4222-8222-222222222222',
                    'boot_uuid': '1234-ABCD', 'config_root': str(self.root)}
        text = recovery_instructions(self.bundle, manifest)
        self.assertIn('--skip-grub', text)
        self.assertIn('boot.tar', text)
        self.assertIn('config.tar', text)
        self.assertIn('live USB', text)


class LocalAssetBackupTests(unittest.TestCase):
    def test_ignored_personal_art_notes_and_profiles_remain_in_private_backups(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'.config';root.mkdir()
            names=['themes/custom/wallpaper.png','fastfetch/dark-floral.txt','xpad/content-example','nwg-displays/profiles/custom.json','systemd/user/workmanager-example.service']
            for name in names:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'private local fixture')
            archive_config(root,Path(folder)/'config.tar',[])
            with tarfile.open(Path(folder)/'config.tar') as archive:
                for name in names:
                    self.assertEqual(archive.extractfile('config/'+name).read(),b'private local fixture')
            for name in names:self.assertEqual((root/name).read_bytes(),b'private local fixture')


class PersonalThemeBackupTests(unittest.TestCase):
    def test_a_personal_theme_comes_back_whole_from_a_recovery_archive(self):
        import theme_maker as maker
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            root = base / '.config'
            (root / 'themes').mkdir(parents=True)
            picture = base / 'mine.png'
            picture.write_bytes(b'\x89PNG wallpaper')
            colors = maker.from_accent('#4fa3a5')
            slug = maker.create(root, 'Sea Glass', colors, picture, 'my own', corners='round',
                                font='Inter', terminal='wallpaper')
            (root / 'themes/linked').symlink_to(root / 'themes' / slug)  # never followed
            archive_config(root, base / 'config.tar', [])
            staging = base / 'staging'
            staging.mkdir()
            with tarfile.open(base / 'config.tar') as archive:
                names = archive.getnames()
                archive.extractall(staging, filter='tar')
            for name in ('theme.json', 'colors.conf', 'kitty.conf', 'wallpaper.png'):
                self.assertIn(f'config/themes/{slug}/{name}', names)
            self.assertFalse(any('themes/linked' in n for n in names))
            restored = maker.load(staging / 'config', slug)
            self.assertEqual(restored['colors'], maker.load(root, slug)['colors'])
            self.assertEqual((restored['name'], restored['corners'], restored['font'], restored['terminal']),
                             ('Sea Glass', 'round', 'Inter', 'wallpaper'))
            self.assertEqual(Path(restored['wallpaper']).read_bytes(), b'\x89PNG wallpaper')
            self.assertEqual((staging / f'config/themes/{slug}/kitty.conf').read_text(),
                             (root / f'themes/{slug}/kitty.conf').read_text())
