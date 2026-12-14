import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr
import io

loader = importlib.machinery.SourceFileLoader('floral', str((Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'desktop/floral'))
spec = importlib.util.spec_from_loader(loader.name, loader)
floral = importlib.util.module_from_spec(spec)
loader.exec_module(floral)


class ControlTests(unittest.TestCase):
    def test_settings_passes_page_as_one_argument(self):
        with patch.object(floral.os, 'execv') as execute:
            floral.settings('Power & notifications')
        self.assertEqual(execute.call_args.args[1][-2:], ['--page', 'Power & notifications'])

    def test_menu_ignores_cancelled_and_unrecognized_input(self):
        for code, choice in ((1, ''), (0, 'anything; dangerous')):
            with patch.object(floral.subprocess, 'run', return_value=subprocess.CompletedProcess([], code, choice, '')), \
                 patch.object(floral.os, 'execv') as execute:
                floral.menu()
            execute.assert_not_called()

    def test_menu_opens_the_same_native_settings(self):
        with patch.object(floral, 'settings') as settings:
            floral.menu('Bluetooth')
        settings.assert_called_once_with('Bluetooth')

    def test_menu_falls_back_to_rofi_when_the_overlay_cannot_start(self):
        replies = [subprocess.CompletedProcess([], 1, '', ''), subprocess.CompletedProcess([], 0, 'Sound\n', '')]
        with patch.object(floral.subprocess, 'run', side_effect=replies) as run, \
             patch.object(floral, 'settings') as settings:
            floral.menu()
        self.assertEqual(run.call_args_list[1].args[0][0], 'rofi')
        settings.assert_called_once_with('Sound')

    def test_update_is_plan_only_without_apply(self):
        with patch('sys.argv', ['floral', 'update']), \
             patch.object(floral, 'update_plan', return_value={'steps': [], 'blockers': []}), \
             patch.object(floral, 'run_update') as update, redirect_stdout(io.StringIO()):
            self.assertEqual(floral.main(), 0)
        update.assert_not_called()

    def test_menu_opens_only_the_read_only_update_plan(self):
        with patch.object(floral.os, 'execvp') as execute:
            floral.menu('Update plan')
        self.assertEqual(execute.call_args.args[1][-1], 'update')
        self.assertNotIn('--apply', execute.call_args.args[1])

    def test_recovery_has_no_restore_execution_option(self):
        with patch('sys.argv', ['floral', 'recovery', '--restore']), \
             patch.object(floral, 'run_update') as update, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                floral.main()
        self.assertEqual(error.exception.code, 2)
        update.assert_not_called()
