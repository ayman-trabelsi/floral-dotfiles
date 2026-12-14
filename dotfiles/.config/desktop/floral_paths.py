"""Where Floral's files are.

The repository is cloned to ~/.local/share/floral-dotfiles, and each top-level
entry of its dotfiles/.config folder is linked into ~/.config:

- CONFIG: the folder apps read, normally ~/.config. Personal and generated files are
  written through it, so a file in a linked folder lands in the clone (Git ignores it)
  and a file in Floral-only folders such as kitty/ or dark-floral/ stays in ~/.config.
- SOURCE: the tracked copy, <clone>/dotfiles/.config. Git commands run here, so paths
  they print are relative to it, like paths in ~/.config.
- REPO: the clone itself (VERSION, CHANGELOG.md, setup/).

Run from a plain checkout (tests, CI), all three point into that checkout.
"""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent
REPO = SOURCE.parent.parent if SOURCE.parent.name == 'dotfiles' else SOURCE
DEFAULT_CLONE = Path.home() / '.local/share/floral-dotfiles'


def config_home(home=None):
    """~/.config when it links to this copy of Floral, otherwise this copy's own folder."""
    folder = Path(home or os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    try:
        if (folder / HERE.name).resolve() == HERE:
            return folder
    except OSError:
        pass
    return SOURCE


CONFIG = config_home()


def floral_link(path, root):
    """True for a top-level entry of root that is Floral's own link into its tracked folder.

    Code that refuses to write through symlinks (so a planted link can't send a write
    elsewhere) still accepts these: they are how Floral is installed.
    """
    path, root = Path(path), Path(root)
    if path.parent != root or not path.is_symlink():
        return False
    try:
        return path.resolve() == (root / 'desktop').resolve().parent / path.name
    except OSError:
        return False


def source_of(root):
    """The tracked folder behind a config folder (where Git commands run): <clone>/dotfiles/.config."""
    return (Path(root) / 'desktop').resolve().parent
