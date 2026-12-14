"""AI assistants: Super+A picker and direct keys for Claude Code, Codex and Gemini CLI."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
SCRIPT = ROOT / 'hypr/scripts/ai_cli.sh'


class AiCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.bin = self.home / 'bin'
        self.bin.mkdir()
        self.log = self.home / 'log'
        self.stub('kitty', f'echo "kitty $*" >> {self.log}')
        self.stub('notify-send', f'echo "notify $*" >> {self.log}')
        self.stub('curl', 'exit 0')  # the local server answers /health
        for tool in ('claude', 'codex', 'gemini'):
            self.stub(tool, 'exit 0')
        self.env = dict(os.environ, HOME=str(self.home), PATH=f'{self.bin}:/usr/bin:/bin',
                        LLAMA_MODEL_FILE=str(self.home / 'model'))

    def tearDown(self):
        self.temp.cleanup()

    def stub(self, name, body, where=None):
        path = (where or self.bin) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'#!/bin/sh\n{body}\n')
        path.chmod(0o755)

    def local_ai(self):
        self.stub('llama-ctl.sh', f'echo "llama $*" >> {self.log}', self.home / '.config/waybar/scripts')
        self.stub('llama-server', 'exit 0', self.home / 'llama.cpp')
        (self.home / '.config/llama.env').write_text('LLAMA_API_KEY=secret-key\n')
        (self.home / 'model').write_text('Qwen3.5-9B\n')

    def run_script(self, *args):
        result = subprocess.run(['bash', str(SCRIPT), *args], env=self.env, capture_output=True,
                                text=True, timeout=20)
        return result, self.log.read_text() if self.log.exists() else ''

    def test_last_reopens_the_previous_assistant_and_mode(self):
        self.local_ai()
        self.run_script('codex', 'local')
        self.log.unlink()
        _result, log = self.run_script('--last')
        self.assertIn('codex -c model_provider=floral-llama', log)

    def test_toggle_local_stops_a_running_server(self):
        self.local_ai()
        _result, log = self.run_script('--toggle-local')
        self.assertIn('llama stop', log)
        self.stub('curl', 'exit 7')  # nothing answers: start it
        _result, log = self.run_script('--toggle-local')
        self.assertIn('llama start', log)

    def test_cloud_opens_the_tool_in_kitty(self):
        _result, log = self.run_script('codex')
        self.assertIn('kitty --class floral-ai --title Codex codex', log)

    def test_claude_local_points_at_the_llama_server_with_its_model(self):
        self.local_ai()
        _result, log = self.run_script('claude', 'local')
        self.assertIn('ANTHROPIC_BASE_URL=http://127.0.0.1:8001', log)
        self.assertIn('ANTHROPIC_API_KEY=secret-key', log)
        self.assertIn('ANTHROPIC_MODEL=Qwen3.5-9B', log)
        self.assertTrue(log.rstrip().endswith('claude'))

    def test_codex_local_uses_a_responses_provider(self):
        self.local_ai()
        _result, log = self.run_script('codex', 'local')
        self.assertIn('model_provider=floral-llama', log)
        self.assertIn('base_url = "http://127.0.0.1:8001/v1"', log)
        self.assertIn('wire_api = "responses"', log)
        self.assertIn('-m Qwen3.5-9B', log)
        self.assertNotIn('secret-key', log.split('codex', 1)[1])  # the key goes in the environment

    def test_local_without_the_module_says_how_to_set_it_up(self):
        _result, log = self.run_script('claude', 'local')
        self.assertIn('floral module enable local-ai', log)
        self.assertNotIn('kitty', log)

    def test_gemini_has_no_local_mode(self):
        self.local_ai()
        _result, log = self.run_script('gemini', 'local')
        self.assertIn('no local mode', log)
        self.assertIn('--title Gemini CLI gemini', log)

    def test_missing_tool_shows_the_install_command(self):
        (self.bin / 'codex').unlink()
        result, log = self.run_script('codex')
        self.assertEqual(result.returncode, 1)
        self.assertIn('npm install -g @openai/codex', log)

    def test_list_offers_cloud_then_local(self):
        result, _log = self.run_script('--list')
        self.assertEqual(result.stdout.split('\n')[:5], ['Claude Code', 'Codex', 'Gemini CLI',
                                                          'Claude Code (local model)', 'Codex (local model)'])
        self.assertNotIn('Gemini CLI (local model)', result.stdout)

    def test_llama_server_is_found_on_path_or_in_a_build_folder(self):
        self.local_ai()
        (self.home / 'llama.cpp/llama-server').unlink()
        _result, log = self.run_script('claude', 'local')
        self.assertIn('floral module enable local-ai', log)
        self.stub('llama-server', 'exit 0', self.home / 'llama.cpp/build/bin')
        _result, log = self.run_script('claude', 'local')
        self.assertIn('ANTHROPIC_BASE_URL=http://127.0.0.1:8001', log)
        (self.home / 'llama.cpp/build/bin/llama-server').unlink()
        self.stub('llama-server', 'exit 0')  # installed from a package
        self.log.unlink()
        _result, log = self.run_script('codex', 'local')
        self.assertIn('model_provider=floral-llama', log)

    def test_bar_llama_menu_opens_the_assistants_on_the_running_model(self):
        text = (ROOT / 'waybar/scripts/llama-ctl.sh').read_text()
        self.assertIn('"$AI_CLI" claude local', text)
        self.assertIn('"$AI_CLI" codex local', text)

    def test_keys_are_bound(self):
        text = (ROOT / 'hypr/modules/keybinds.lua').read_text()
        for combo, args in (('SUPER + A"', '(ai)'), ('SUPER + ALT + C"', 'claude"'),
                            ('SUPER + ALT + SHIFT + C"', 'claude local"'), ('SUPER + ALT + X"', 'codex"'),
                            ('SUPER + ALT + SHIFT + X"', 'codex local"'), ('SUPER + ALT + I"', 'gemini"')):
            line = next(line for line in text.splitlines() if combo in line)
            self.assertIn(args, line)


if __name__ == '__main__':
    unittest.main()


class AiStatusTests(unittest.TestCase):
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('ai_status', ROOT / 'waybar/scripts/ai_status.py')
        self.status = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.status)

    def test_idle_running_busy_and_local(self):
        state = self.status.state
        idle = state({}, set(), None, {'claude'})
        self.assertEqual((idle['class'], idle['text']), (['idle'], self.status.SPARKLE))
        self.assertIn('Claude Code · ready', idle['tooltip'])
        self.assertIn('Gemini CLI · not installed', idle['tooltip'])
        running = state({'claude': [1]}, set(), None, {'claude'})
        self.assertEqual(running['class'], ['running'])
        self.assertTrue(running['text'].endswith(' Claude'))
        busy = state({'claude': [1], 'codex': [2]}, {'codex'}, 'Qwen3.5-9B', {'claude', 'codex'})
        self.assertEqual(busy['class'], ['busy', 'local'])
        self.assertIn('Claude +1', busy['text'])
        self.assertIn('Codex · working', busy['tooltip'])
        self.assertIn('Local model · Qwen3.5-9B', busy['tooltip'])

    def test_hidden_without_any_assistant(self):
        self.assertEqual(self.status.state({}, set(), None, set())['text'], '')

    def test_finds_assistants_in_a_terminal_only(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            for pid, argv, tty in ((10, b'node\0/usr/lib/node_modules/codex/bin/codex\0', 34816),
                                   (11, b'/usr/bin/claude\0', 34817), (12, b'/opt/claude\0--app\0', 0),
                                   (13, b'bash\0', 34816)):
                (proc / str(pid)).mkdir()
                (proc / str(pid) / 'cmdline').write_bytes(argv)
                (proc / str(pid) / 'stat').write_text(f'{pid} (x) S 1 1 1 {tty} 0 0 0 0 0 0 5 7 0 0')
            self.assertEqual(self.status.running(proc), {'codex': [10], 'claude': [11]})
            self.assertEqual(self.status.cpu_ticks(10, proc), 12)
