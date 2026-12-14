"""Quick settings tiles: the glyph and the name come apart from right.json labels."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parent.parent / 'dotfiles/.config/swaync/quick_panel.py'


def load_split_label():
    tree = ast.parse(SOURCE.read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'split_label')
    space = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), space)
    return space['split_label']


class Tiles(unittest.TestCase):
    def test_split_label(self):
        split_label = load_split_label()
        self.assertEqual(split_label('\U000f05a9  Wi-Fi'), ('\U000f05a9', 'Wi-Fi'))
        self.assertEqual(split_label('\U000f0176  Stay awake'), ('\U000f0176', 'Stay awake'))
        self.assertEqual(split_label('Silent'), ('', 'Silent'))
        self.assertEqual(split_label('My long  label'), ('', 'My long  label'))


if __name__ == '__main__':
    unittest.main()
