"""Check local template behavior without launching the model or reading secrets."""
from pathlib import Path
import unittest
from jinja2 import Environment


def reject(message):
    raise ValueError(message)


class TemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        environment = Environment()
        environment.globals['raise_exception'] = reject
        cls.template = environment.from_string(
            ((Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'llama/qwen35-claude.jinja').read_text())

    def render(self, messages, **options):
        return self.template.render(messages=messages, add_generation_prompt=True,
                                    **options)

    def test_late_system_instructions_are_preserved_once_before_user_turns(self):
        result = self.render([
            {'role': 'system', 'content': 'Initial rules.'},
            {'role': 'user', 'content': 'First question.'},
            {'role': 'assistant', 'content': 'First answer.'},
            {'role': 'system', 'content': [{'type': 'text', 'text': 'Later rules.'}]},
            {'role': 'user', 'content': 'Next question.'},
        ])
        self.assertTrue(result.lstrip().startswith('<|im_start|>system\nInitial rules.\n\nLater rules.<|im_end|>'))
        self.assertEqual(result.count('Later rules.'), 1)
        self.assertLess(result.index('First question.'), result.index('First answer.'))
        self.assertLess(result.index('First answer.'), result.index('Next question.'))

    def test_tools_and_tool_round_trip_keep_qwen_markers(self):
        result = self.render([
            {'role': 'user', 'content': 'Read a file.'},
            {'role': 'assistant', 'content': '', 'tool_calls': [
                {'function': {'name': 'read_file', 'arguments': {'path': 'demo.txt'}}}]},
            {'role': 'tool', 'content': 'File contents.'},
        ], tools=[{'type': 'function', 'function': {'name': 'read_file'}}])
        self.assertIn('<tools>', result)
        self.assertIn('<function=read_file>\n<parameter=path>\ndemo.txt\n</parameter>', result)
        self.assertIn('<tool_response>\nFile contents.\n</tool_response>', result)

    def test_user_images_and_videos_keep_vision_markers(self):
        result = self.render([{'role': 'user', 'content': [
            {'type': 'image', 'image': 'image'}, {'type': 'video', 'video': 'video'},
            {'type': 'text', 'text': 'Describe these.'}]}])
        self.assertIn('<|vision_start|><|image_pad|><|vision_end|>', result)
        self.assertIn('<|vision_start|><|video_pad|><|vision_end|>', result)
        self.assertIn('Describe these.', result)

    def test_system_images_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'System message cannot contain images'):
            self.render([{'role': 'system', 'content': [{'type': 'image'}]},
                         {'role': 'user', 'content': 'Hello'}])

    def test_empty_messages_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'No messages provided'):
            self.render([])

    def test_thinking_prompt_follows_requested_mode(self):
        messages = [{'role': 'user', 'content': 'Hello'}]
        self.assertTrue(self.render(messages, enable_thinking=True).endswith('<think>\n'))
        self.assertTrue(self.render(messages, enable_thinking=False).endswith('<think>\n\n</think>\n\n'))


if __name__ == '__main__':
    unittest.main()
