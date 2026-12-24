"""bootstrap.sh clones Floral, links its folders into ~/.config and backs up only what it replaces."""
import os
import shutil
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


REPO = SCRIPT.parent.parent
FAKES = {
    'pacman': 'if [ "$1" = -T ]; then shift; printf "%s\\n" "$@"; exit 127; fi; exit 1',
    'sudo': 'echo "sudo $*" >> "$HOME/../sudo.log"; exit 0',
    'systemctl': ('case "$*" in *show-environment*) [ -z "$NO_USER_MANAGER" ] || exit 1; echo PATH=/bin;; '
                  '*display-manager*) echo display-manager.service;; *) exit 1;; esac'),
}


def fake_bin(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in FAKES.items():
        (folder / name).write_text('#!/bin/sh\n' + body + '\n')
        (folder / name).chmod(0o755)
    return folder


def full_source(src):
    """A repository holding the real Floral files (so the real installer can plan and check)."""
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=REPO).decode().split('\0')
    for name in filter(None, names):
        path = REPO / name
        if path.is_file() and not path.is_symlink():
            (src / name).parent.mkdir(parents=True, exist_ok=True)
            (src / name).write_bytes(path.read_bytes())
            (src / name).chmod(path.stat().st_mode)
        elif path.is_symlink():
            (src / name).parent.mkdir(parents=True, exist_ok=True)
            (src / name).symlink_to(os.readlink(path))
    git = lambda *a: subprocess.run(['git', '-C', str(src), *a], check=True, capture_output=True)
    git('init', '-q', '-b', 'main')
    git('add', '-f', '.')
    git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'init')
    return src


def new_commit(src, text):
    (src / 'dotfiles/.config/hypr/hyprland.lua').write_text(text)
    git = lambda *a: subprocess.run(['git', '-C', str(src), *a], check=True, capture_output=True, text=True)
    git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qam', text)
    return git('rev-parse', 'HEAD').stdout.strip()


def head(repo):
    return subprocess.run(['git', '-C', str(repo), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()


@unittest.skipIf(os.geteuid() == 0, 'bootstrap.sh refuses to run as root')
class SafeBootstrap(unittest.TestCase):
    """Plan first, check before moving, journal every move, install exactly one commit."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.home = self.tmp / 'home'
        self.cfg = self.home / '.config'
        (self.cfg / 'hypr').mkdir(parents=True)
        (self.cfg / 'hypr/mine.conf').write_text('old hypr')
        (self.cfg / 'waybar').mkdir()
        (self.cfg / 'waybar/config').write_text('old bar')
        (self.cfg / 'Code').mkdir()
        self.env = {**os.environ, 'HOME': str(self.home),
                    'PATH': str(fake_bin(self.tmp / 'bin')) + ':' + os.environ['PATH']}
        self.env.pop('XDG_CONFIG_HOME', None)

    def bootstrap(self, *args, script=SCRIPT):
        return subprocess.run(['bash', str(script), *args], env=self.env, capture_output=True, text=True, timeout=120)

    def snapshot(self):
        return sorted((str(p.relative_to(self.home)), p.is_symlink()) for p in self.home.rglob('*')
                      if '__pycache__' not in p.parts)

    def test_dry_run_on_a_fresh_home_prints_the_whole_plan_and_changes_nothing(self):
        src = full_source(self.tmp / 'src')
        before = self.snapshot()
        result = self.bootstrap('--dry-run', '--url', src.as_uri(), '--firewall')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        out = result.stdout
        self.assertIn(f'Revision: {head(src)} (branch main of {src.as_uri()})', out)
        self.assertIn('  - hypr', out)
        self.assertIn('  - waybar', out)
        self.assertNotIn('  - Code', out)
        self.assertIn('to install:', out)
        self.assertIn('waybar.service', out)
        self.assertIn('Firewall (ufw, --firewall)', out)
        self.assertIn('Login: SDDM enabled', out)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.tmp / 'sudo.log').exists())

    def test_the_cloned_installer_dry_run_prints_the_same_plan(self):
        src = full_source(self.tmp / 'src')
        before = self.snapshot()
        result = subprocess.run(['bash', str(src / 'setup/install.sh'), '--dry-run'], env=self.env,
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f'Revision: {head(src)}', result.stdout)
        self.assertIn('  - hypr', result.stdout)
        self.assertIn('Firewall: left as it is', result.stdout)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.tmp / 'sudo.log').exists())

    def test_an_invalid_option_moves_nothing(self):
        src = full_source(self.tmp / 'src')
        before = self.snapshot()
        result = self.bootstrap('--url', src.as_uri(), '--keyboard', 'fr;rm')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Nothing was moved', result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_no_user_service_manager_moves_nothing(self):
        src = full_source(self.tmp / 'src')
        self.env['NO_USER_MANAGER'] = '1'
        before = self.snapshot()
        result = self.bootstrap('--url', src.as_uri())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('user service manager', result.stderr)
        self.assertEqual(self.snapshot(), before)

    def interrupted(self):
        src = self.tmp / 'src'
        make_source(src)
        (src / 'dotfiles/.config/waybar').mkdir()
        (src / 'dotfiles/.config/waybar/config').write_text('floral bar')
        (src / 'dotfiles/.config/.gitignore').write_text('/*\n!/hypr/\n!/desktop/\n!/waybar/\n!/.gitignore\n')
        git = lambda *a: subprocess.run(['git', '-C', str(src), *a], check=True, capture_output=True)
        git('init', '-q', '-b', 'main'); git('add', '.')
        git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'init')
        # Moving a folder to another parent needs write access to it: this one can't move.
        (self.cfg / 'waybar').chmod(0o555)
        self.addCleanup((self.cfg / 'waybar').chmod, 0o755)
        result = self.bootstrap('--no-install', str(src))
        self.assertNotEqual(result.returncode, 0)
        backup = Path((self.home / '.floral-backup-path').read_text().strip())
        journal = (backup / '.floral-moves').read_text()
        self.assertIn('moved hypr', journal)
        self.assertIn('moving waybar', journal)
        self.assertNotIn('moved waybar', journal)
        self.assertEqual((backup / 'hypr/mine.conf').read_text(), 'old hypr')
        self.assertEqual((self.cfg / 'waybar/config').read_text(), 'old bar')
        (self.cfg / 'waybar').chmod(0o755)
        return src, backup

    def test_an_interrupted_run_can_be_rolled_back(self):
        src, backup = self.interrupted()
        result = self.bootstrap('--rollback')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.cfg / 'hypr').is_symlink())
        self.assertEqual((self.cfg / 'hypr/mine.conf').read_text(), 'old hypr')
        self.assertEqual((self.cfg / 'waybar/config').read_text(), 'old bar')
        self.assertFalse((self.home / '.floral-backup-path').exists())

    def test_an_interrupted_run_resumes_with_the_same_backup(self):
        src, backup = self.interrupted()
        result = self.bootstrap('--no-install', str(src))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Finishing the bootstrap that stopped earlier', result.stdout)
        self.assertEqual(Path((self.home / '.floral-backup-path').read_text().strip()), backup)
        self.assertEqual((backup / 'hypr/mine.conf').read_text(), 'old hypr')
        self.assertEqual((backup / 'waybar/config').read_text(), 'old bar')
        self.assertTrue((self.cfg / 'waybar').is_symlink())
        self.assertTrue((backup / '.floral-moves').read_text().endswith('done\n'))

    def test_the_planned_commit_is_installed_even_if_the_branch_moves(self):
        src = self.tmp / 'src'
        commit(src)
        planned = head(src)
        # A git that advances the branch right after bootstrap has read it.
        real = shutil.which('git')
        wrapper = self.tmp / 'bin/git'
        wrapper.write_text(f'#!/bin/sh\n"{real}" "$@"; status=$?\n'
                           f'if [ "$1" = ls-remote ] && [ ! -e "{self.tmp}/moved" ]; then touch "{self.tmp}/moved"; '
                           f'echo v2 > "{src}/dotfiles/.config/hypr/hyprland.lua"; '
                           f'"{real}" -C "{src}" -c user.name=t -c user.email=t@example.invalid commit -qam v2; fi\n'
                           'exit $status\n')
        wrapper.chmod(0o755)
        result = self.bootstrap('--no-install', src.as_uri())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(head(src), planned)  # the branch did move
        clone = self.home / '.local/share/floral-dotfiles'
        self.assertEqual(head(clone), planned)
        self.assertIn(planned, result.stdout)
        read = lambda *a: subprocess.run(['git', '-C', str(clone), *a], capture_output=True, text=True).stdout.strip()
        self.assertEqual(read('config', 'branch.main.merge'), 'refs/heads/main')
        self.assertEqual(read('remote', 'get-url', 'origin'), src.as_uri())

    def test_a_pinned_commit_and_a_fork_branch(self):
        src = self.tmp / 'src'
        commit(src)
        first = head(src)
        new_commit(src, 'v2\n')
        result = self.bootstrap('--no-install', '--url', src.as_uri(), '--commit', first)
        self.assertEqual(result.returncode, 0, result.stderr)
        clone = self.home / '.local/share/floral-dotfiles'
        self.assertEqual(head(clone), first)
        self.assertEqual((self.cfg / 'hypr/hyprland.lua').read_text(), 'floral\n')
        fork = self.tmp / 'fork'
        subprocess.run(['git', 'clone', '-q', str(src), str(fork)], check=True)
        subprocess.run(['git', '-C', str(fork), 'checkout', '-qb', 'feature'], check=True)
        tip = new_commit(fork, 'feature\n')
        self.env['HOME'] = str(self.tmp / 'other-home')  # a PC without Floral yet
        self.assertIn(f'Revision: {tip} (branch feature of {fork.as_uri()})',
                      self.bootstrap('--dry-run', '--url', fork.as_uri(), '--branch', 'feature').stdout)

    def test_a_local_clone_installs_the_commit_it_has_checked_out(self):
        origin, copy = self.tmp / 'origin', self.tmp / 'copy'
        commit(origin, with_setup=True)
        chosen = head(origin)
        new_commit(origin, 'newer\n')
        subprocess.run(['git', 'clone', '-q', str(origin), str(copy)], check=True)
        subprocess.run(['git', '-C', str(copy), 'checkout', '-q', chosen], check=True)
        result = self.bootstrap('--no-install', script=copy / 'setup/bootstrap.sh')
        self.assertEqual(result.returncode, 0, result.stderr)
        clone = self.home / '.local/share/floral-dotfiles'
        self.assertEqual(head(clone), chosen)
        self.assertEqual(subprocess.run(['git', '-C', str(clone), 'remote', 'get-url', 'origin'],
                                        capture_output=True, text=True).stdout.strip(), str(origin))


def commit(src, with_setup=False):
    """A tiny Floral repository; with_setup adds the real setup scripts and a stub installer step."""
    make_source(src)
    if with_setup:
        (src / 'setup').mkdir(exist_ok=True)
        (src / 'setup/bootstrap.sh').write_text(SCRIPT.read_text())
        real = (SCRIPT.parent / 'install.sh').read_text()
        # Stop the real installer right after its "is Floral linked?" check and record who ran.
        cut = real.index('for tool in sudo pacman git systemctl')
        stub = real[:cut] + '$preflight_only && exit 0\nprintf "%s\\n%s\\n" "$repo" "${all_args[*]}" > "$HOME/installed"\nexit 0\n'
        (src / 'setup/install.sh').write_text(stub)
    git = lambda *a: subprocess.run(['git', '-C', str(src), *a], check=True, capture_output=True)
    git('init', '-q', '-b', 'main')
    git('add', '.')
    git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'init')


if __name__ == '__main__':
    unittest.main()
