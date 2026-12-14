"""bootstrap.sh clones Floral, links its folders into ~/.config and backs up only what it replaces."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / 'setup/bootstrap.sh'


def make_source(src, text='floral\n'):
    conf = src / 'dotfiles/.config'
    (conf / 'hypr').mkdir(parents=True, exist_ok=True)
    (conf / 'desktop').mkdir(exist_ok=True)
    (conf / 'desktop/floral').write_text('# fixture\n')
    (conf / 'hypr/hyprland.lua').write_text(text)
    (conf / '.gitignore').write_text('/*\n!/hypr/\n!/desktop/\n!/.gitignore\n')


@unittest.skipIf(os.geteuid() == 0, 'bootstrap.sh refuses to run as root')
class Bootstrap(unittest.TestCase):
    def test_installs_beside_other_apps(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src, home = tmp / 'src', tmp / 'home'
            git = lambda *a: subprocess.run(['git', '-C', str(src), *a], check=True, capture_output=True)
            make_source(src)
            git('init', '-q', '-b', 'main')
            git('add', '.')
            git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'init')
            cfg = home / '.config'
            (cfg / 'hypr').mkdir(parents=True)
            (cfg / 'hypr/mine.conf').write_text('old hypr')
            (cfg / 'Code').mkdir()
            (cfg / 'Code/settings.json').write_text('{}')
            env = {**os.environ, 'HOME': str(home)}
            env.pop('XDG_CONFIG_HOME', None)
            run = lambda: subprocess.run(['bash', str(SCRIPT), '--no-install', str(src)], env=env, capture_output=True, text=True)

            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            clone = home / '.local/share/floral-dotfiles'
            self.assertTrue((cfg / 'hypr').is_symlink())
            self.assertEqual((cfg / 'hypr').resolve(), (clone / 'dotfiles/.config/hypr').resolve())
            self.assertEqual((cfg / 'hypr/hyprland.lua').read_text(), 'floral\n')
            self.assertFalse(os.path.lexists(cfg / '.gitignore'))
            self.assertFalse((cfg / '.git').exists())
            self.assertEqual((cfg / 'Code/settings.json').read_text(), '{}')  # untouched
            backup = Path((home / '.floral-backup-path').read_text().strip())
            self.assertEqual((backup / 'hypr/mine.conf').read_text(), 'old hypr')
            self.assertFalse((backup / 'Code').exists())
            status = subprocess.run(['git', '-C', str(clone), 'status', '--porcelain'], capture_output=True, text=True)
            self.assertEqual(status.stdout, '')
            self.assertNotEqual(run().returncode, 0)  # refuses to run twice


    def test_dry_run_lists_what_would_move_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src, home = tmp / 'src', tmp / 'home'
            git = lambda *a: subprocess.run(['git', '-C', str(src), *a], check=True, capture_output=True)
            make_source(src)
            (src / 'README.md').write_text('readme\n')
            git('init', '-q', '-b', 'main')
            git('add', '.')
            git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'init')
            cfg = home / '.config'
            (cfg / 'hypr').mkdir(parents=True)
            (cfg / 'hypr/mine.conf').write_text('old hypr')
            (cfg / 'Code').mkdir()
            (cfg / 'README.md').write_text('not floral\n')  # repository files are not linked
            env = {**os.environ, 'HOME': str(home)}
            env.pop('XDG_CONFIG_HOME', None)
            result = subprocess.run(['bash', str(SCRIPT), '--dry-run', str(src)], env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('  - hypr', result.stdout)
            self.assertNotIn('README', result.stdout)
            self.assertNotIn('Code', result.stdout)
            self.assertEqual(sorted(p.name for p in home.iterdir()), ['.config'])
            self.assertEqual(sorted(p.name for p in cfg.iterdir()), ['Code', 'README.md', 'hypr'])
            self.assertEqual((cfg / 'hypr/mine.conf').read_text(), 'old hypr')

    def test_downloads_only_the_latest_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src, home = tmp / 'src', tmp / 'home'
            git = lambda *a: subprocess.run(['git', '-C', str(src), *a], check=True, capture_output=True)
            src.mkdir(parents=True)
            git('init', '-q', '-b', 'main')
            for n in (1, 2):
                make_source(src, f'v{n}\n')
                git('add', '.')
                git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', f'v{n}')
            env = {**os.environ, 'HOME': str(home)}
            env.pop('XDG_CONFIG_HOME', None)
            # file:// so Git takes the network path; plain local paths ignore --depth.
            result = subprocess.run(['bash', str(SCRIPT), '--no-install', src.as_uri()], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            cfg = home / '.config'
            clone = home / '.local/share/floral-dotfiles'
            read = lambda *a: subprocess.run(['git', '-C', str(clone), *a], capture_output=True, text=True).stdout.strip()
            self.assertEqual(read('rev-parse', '--is-shallow-repository'), 'true')
            self.assertEqual(read('rev-list', '--count', 'HEAD'), '1')
            self.assertEqual((cfg / 'hypr/hyprland.lua').read_text(), 'v2\n')
            # floral update fetches main only; that still works from a shallow checkout.
            self.assertEqual(read('config', 'branch.main.merge'), 'refs/heads/main')

    def test_one_command_from_a_fresh_copy(self):
        """install.sh run from any clone sets Floral up from that clone's origin, then installs."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            origin, copy, home = tmp / 'origin', tmp / 'copy', tmp / 'home'
            commit(origin, with_setup=True)
            subprocess.run(['git', 'clone', '-q', str(origin), str(copy)], check=True)
            env = {**os.environ, 'HOME': str(home)}
            env.pop('XDG_CONFIG_HOME', None)
            result = subprocess.run(['bash', str(copy / 'setup/install.sh'), '--keyboard', 'fr', '--aur'],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            clone = home / '.local/share/floral-dotfiles'
            self.assertEqual((home / '.config/hypr').resolve(), (clone / 'dotfiles/.config/hypr').resolve())
            # The installer that ran is the installed one, with the options passed along.
            self.assertEqual((home / 'installed').read_text().split('\n')[0], str(clone.resolve()))
            self.assertIn('--keyboard fr --aur', (home / 'installed').read_text())
            self.assertIn(f'{copy.resolve()} is no longer needed', result.stdout)

            # Running the copy's installer again goes to the installed one, not to bootstrap.
            (home / 'installed').unlink()
            result = subprocess.run(['bash', str(copy / 'setup/install.sh')], env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('running the installer from there', result.stdout)

    def test_uses_a_clone_already_in_place(self):
        """Cloning straight to ~/.local/share/floral-dotfiles and running its install.sh works."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            origin, home = tmp / 'origin', tmp / 'home'
            commit(origin, with_setup=True)
            clone = home / '.local/share/floral-dotfiles'
            subprocess.run(['git', 'clone', '-q', str(origin), str(clone)], check=True)
            env = {**os.environ, 'HOME': str(home)}
            env.pop('XDG_CONFIG_HOME', None)
            result = subprocess.run(['bash', str(clone / 'setup/install.sh')], env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn('Using the Floral clone already in', result.stdout)
            self.assertTrue((home / '.config/hypr').is_symlink())
            self.assertTrue((home / 'installed').exists())
            self.assertNotIn('no longer needed', result.stdout)

    def test_no_url_defaults_to_the_official_repository(self):
        text = SCRIPT.read_text()
        self.assertIn('DEFAULT_URL=https://github.com/ayman-trabelsi/floral-dotfiles.git', text)


def commit(src, with_setup=False):
    """A tiny Floral repository; with_setup adds the real setup scripts and a stub installer step."""
    make_source(src)
    if with_setup:
        (src / 'setup').mkdir(exist_ok=True)
        (src / 'setup/bootstrap.sh').write_text(SCRIPT.read_text())
        real = (SCRIPT.parent / 'install.sh').read_text()
        # Stop the real installer right after its "is Floral linked?" check and record who ran.
        cut = real.index('for tool in sudo pacman git systemctl')
        stub = real[:cut] + 'printf "%s\\n%s\\n" "$repo" "${all_args[*]}" > "$HOME/installed"\nexit 0\n'
        (src / 'setup/install.sh').write_text(stub)
    git = lambda *a: subprocess.run(['git', '-C', str(src), *a], check=True, capture_output=True)
    git('init', '-q', '-b', 'main')
    git('add', '.')
    git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'init')


if __name__ == '__main__':
    unittest.main()
