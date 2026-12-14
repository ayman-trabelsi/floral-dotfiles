import json
from pathlib import Path
import tempfile
import unittest

import prune


class PruneTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.parent = Path(folder.name) / 'floral-recovery/1000'
        self.parent.mkdir(parents=True)

    def point(self, ident, ready=True):
        folder = self.parent / ident
        folder.mkdir()
        (folder / 'boot.tar').write_bytes(b'x' * 100)
        (folder / 'manifest.json').write_text(json.dumps(dict(
            backups_ready=ready, backend='timeshift', comment=prune.PREFIX + ident, snapshot='s' + ident)))

    def test_keeps_newest_verified_points_and_their_snapshots(self):
        for ident in ('20261201T1', '20261202T1', '20261203T1', '20261204T1'):
            self.point(ident)
        self.point('20261205T1', ready=False)  # stopped before its snapshot
        points = prune.recovery_points(self.parent)
        snaps = [('timeshift', 's' + p['id'], p['comment']) for p in points if p['ready']]
        snaps.append(('timeshift', 'orphan', prune.PREFIX + '20261101T1'))
        result = prune.plan(points, snaps, keep=2)
        self.assertEqual([p['id'] for p in result['keep']], ['20261204T1', '20261203T1'])
        self.assertEqual(sorted(p['id'] for p in result['folders']), ['20261201T1', '20261202T1', '20261205T1'])
        self.assertEqual(sorted(s[1] for s in result['snapshots']), ['orphan', 's20261201T1', 's20261202T1'])
        self.assertGreater(result['freed'], 300)

    def test_only_floral_snapshots_are_offered(self):
        rows = [{'number': 5, 'description': prune.PREFIX + 'x'}, {'number': 6, 'description': 'timeline'}]
        self.assertEqual(prune.floral_snapshots('snapper', snapper_rows=rows), [('snapper', '5', prune.PREFIX + 'x')])

    def test_apply_deletes_snapshots_then_folders(self):
        self.point('20261201T1')
        points = prune.recovery_points(self.parent)
        ran = []
        class Fake:
            def run(self, *args, stdout=None):
                ran.append(args)
        done = prune.apply(dict(folders=points, snapshots=[('timeshift', 'a', ''), ('snapper', '7', '')]), Fake())
        self.assertEqual(ran, [('sudo', 'timeshift', '--delete', '--snapshot', 'a', '--scripted'),
                               ('sudo', 'snapper', '-c', 'root', 'delete', '7')])
        self.assertFalse((self.parent / '20261201T1').exists())
        self.assertEqual(done[-1], 'recovery point 20261201T1')


if __name__ == '__main__':
    unittest.main()
