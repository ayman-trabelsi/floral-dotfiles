"""Calculator: what people type, both engines, and the history."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import calc

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'


class CalculatorTests(unittest.TestCase):
    def test_typed_forms_are_normalised(self):
        self.assertEqual(calc.normalise('12% of 80'), '(12/100)*80')
        self.assertEqual(calc.normalise('3 × 4 ÷ 2'), '3 * 4 / 2')
        self.assertEqual(calc.normalise('2,5 + 1'), '2.5 + 1')
        self.assertEqual(calc.normalise('5 km to mi'), '5 km to mi')

    def test_launcher_answers_only_what_looks_like_a_sum(self):
        for text in ('2+2', '12% of 80', '5 km to mi', '= pi', 'sqrt(2)', '1920 / 1080'):
            self.assertTrue(calc.looks_like_sum(text), text)
        for text in ('firefox', 'gimp 2', 'steam', '', '=', 'to do'):
            self.assertFalse(calc.looks_like_sum(text), text)
        with patch.object(calc.shutil, 'which', return_value=None):
            self.assertEqual(calc.evaluate('= 2*3'), '6')

    def test_fallback_evaluator(self):
        self.assertEqual(calc.python_eval('12% of 80'), '9.6')
        self.assertEqual(calc.python_eval('2^10'), '1024')
        self.assertEqual(calc.python_eval('sqrt(2)'), '1.414213562')
        self.assertEqual(calc.python_eval('(1 + 2) * 3'), '9')
        for broken in ('3 +', '1/0', 'hello', '__import__("os")', '9**99999', 'open("x")'):
            self.assertIsNone(calc.python_eval(broken), broken)

    def test_without_qalc_the_fallback_answers(self):
        with patch.object(calc.shutil, 'which', return_value=None):
            self.assertEqual(calc.evaluate('1 + 1'), '2')
            self.assertIsNone(calc.evaluate('   '))
            self.assertIsNone(calc.evaluate('3 +'))

    @unittest.skipUnless(shutil.which('qalc'), 'qalc is not installed')
    def test_qalc_answers_and_echoes_count_as_no_answer(self):
        self.assertEqual(calc.qalc_eval('2 + 2'), '4')
        self.assertEqual(calc.qalc_eval('12% of 80'), '9.6')
        self.assertIsNone(calc.qalc_eval('x + 2'))

    def test_history_is_newest_first_without_repeats(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'floral/calculator.json'
            self.assertEqual(calc.history(path), [])
            calc.remember('1+1', '2', path)
            calc.remember('2*3', '6', path)
            calc.remember('1+1', '2', path)
            self.assertEqual([i['expression'] for i in calc.history(path)], ['1+1', '2*3'])
            calc.clear(path)
            self.assertEqual(calc.history(path), [])

    def test_shortcut_opens_the_window_with_a_rofi_fallback(self):
        script = (ROOT / 'hypr/scripts/launcher_tools.sh').read_text()
        self.assertIn('hypr/calculator/calculator.py', script)
        self.assertIn('rofi -show calc', script)


if __name__ == '__main__':
    unittest.main()
