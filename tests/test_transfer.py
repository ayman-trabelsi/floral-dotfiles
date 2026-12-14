import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

import transfer


class TransferTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)

    def machine(self, user):
        home = self.base / user
        root, state = home / '.config', home / '.local/state/floral'
        (root / 'desktop').mkdir(parents=True)
        (root / 'hypr').mkdir()
        state.mkdir(parents=True)
        (root / 'desktop/runtime-files.json').write_text(json.dumps(
            {'personal': ['hypr/hyprland.lua', 'hypr/monitors.lua', 'hypr/hyprpaper.conf'], 'generated': ['design/gtk.css']}))
        subprocess.run(['git', 'init', '-q', str(root)], check=True)
        return home, root, state

    def test_round_trip_moves_home_paths_and_skips_machine_files(self):
        home, root, state = self.machine('alice')
        (root / 'hypr/hyprland.lua').write_text(f'source = {home}/.config/hypr/local.lua\n')
        (root / 'hypr/monitors.lua').write_text('monitor eDP-1\n')
        (root / 'hypr/local.lua').write_text('-- mine\n')
        (root / 'llama.env').write_text('TOKEN=secret\n')
        (home / 'Pictures').mkdir()
        (home / 'Pictures/sea.png').write_bytes(b'\x89PNG' + str(home).encode())
        (root / 'hypr/hyprpaper.conf').write_text(f'path = {home}/Pictures/sea.png\n')
        (state / 'modules.json').write_text('{}\n')
        (state / 'profile').write_text('laptop\n')
        archive = self.base / 'out.tar.gz'
        names = transfer.export(root, home, state, archive)
        self.assertIn('config/hypr/hyprland.lua', names)
        self.assertIn('home/Pictures/sea.png', names)
        self.assertIn('state/modules.json', names)
        for skipped in ('config/hypr/monitors.lua', 'config/llama.env', 'state/profile'):
            self.assertNotIn(skipped, names)
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)

        home2, root2, state2 = self.machine('bob')
        (root2 / 'hypr/hyprland.lua').write_text('old\n')
        files, manifest = transfer.read_archive(archive, root2)
        rows = transfer.plan(files, root2, home2, state2)
        status = {name: s for name, _, _, s in rows}
        self.assertEqual(status['config/hypr/hyprland.lua'], 'changed')
        self.assertEqual(status['config/hypr/local.lua'], 'new')
        backups = self.base / 'backups'
        transfer.apply(rows, root2, home2, state2, backups)
        self.assertEqual((root2 / 'hypr/hyprland.lua').read_text(), f'source = {home2}/.config/hypr/local.lua\n')
        self.assertEqual((root2 / 'hypr/hyprpaper.conf').read_text(), f'path = {home2}/Pictures/sea.png\n')
        self.assertEqual((home2 / 'Pictures/sea.png').read_bytes(), b'\x89PNG' + str(home).encode())
        self.assertEqual((backups / 'config/hypr/hyprland.lua').read_text(), 'old\n')
        self.assertTrue(all(s == 'same' for *_, s in transfer.plan(files, root2, home2, state2)))

    def test_displays_only_when_asked(self):
        home, root, state = self.machine('alice')
        (root / 'hypr/monitors.lua').write_text('monitor eDP-1\n')
        archive = self.base / 'out.tar.gz'
        self.assertIn('config/hypr/monitors.lua', transfer.export(root, home, state, archive, displays=True))
        files, _ = transfer.read_archive(archive, root)
        self.assertIn('config/hypr/monitors.lua', files)

    def forged(self, name, kind=tarfile.REGTYPE):
        archive = self.base / 'forged.tar.gz'
        with tarfile.open(archive, 'w:gz') as tar:
            for member, data in ((transfer.MANIFEST, b'{"format": 1}'), (name, b'x')):
                info = tarfile.TarInfo(member)
                info.size, info.type = len(data), kind if member == name else tarfile.REGTYPE
                if kind == tarfile.SYMTYPE and member == name:
                    info.size, info.linkname, data = 0, '/etc/passwd', b''
                tar.addfile(info, io.BytesIO(data))
        return archive

    def test_unexpected_entries_are_refused(self):
        home, root, state = self.machine('alice')
        for name, kind in (('config/../.bashrc', tarfile.REGTYPE), ('config/waybar/style.css', tarfile.REGTYPE),
                           ('home/.ssh/id_ed25519', tarfile.REGTYPE), ('config/hypr/local.lua', tarfile.SYMTYPE),
                           ('home/.config/hypr/x.png', tarfile.REGTYPE), ('state/profile', tarfile.REGTYPE)):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    transfer.read_archive(self.forged(name, kind), root)

    def test_symlinked_folder_is_not_written_through(self):
        home, root, state = self.machine('alice')
        outside = self.base / 'outside'
        outside.mkdir()
        (root / 'bash').symlink_to(outside)
        rows = [('config/bash/local.sh', root / 'bash/local.sh', b'x', 'new')]
        with self.assertRaises(ValueError):
            transfer.apply(rows, root, home, state, self.base / 'backups')
        self.assertFalse((outside / 'local.sh').exists())


if __name__ == '__main__':
    unittest.main()
