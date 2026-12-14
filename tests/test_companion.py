"""Lifecycle tests for the shared GTK companion (no display needed)."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from calendar_pane import CalendarPane


class CompanionTests(TestCase):
    def test_closed_calendar_does_not_build_a_window(self):
        pane = SimpleNamespace(window=None, opened=False, build=Mock())
        CalendarPane.sync(pane, False)
        pane.build.assert_not_called()

    def test_first_open_builds_calendar_and_later_signals_do_not_rebuild_it(self):
        pane = SimpleNamespace(window=None, opened=False, build=Mock(),
                               css=Mock(), place=Mock(), select_today=Mock(),
                               calendar=Mock(), update_input_region=Mock(),
                               cancel_release=Mock())
        pane.build.side_effect = lambda: setattr(pane, 'window', Mock())
        CalendarPane.sync(pane, True)
        CalendarPane.sync(pane, True)
        pane.build.assert_called_once()
        pane.window.show_all.assert_called_once()

    def test_quick_settings_commands_use_shared_controller(self):
        for option, method in [('quick-settings', 'on_activate'),
                               ('close-quick-settings', 'close')]:
            with self.subTest(option=option):
                pane = SimpleNamespace(quick=Mock(), ensure_started=Mock(),
                                       activate_pane=Mock())
                args = Mock()
                args.get_options_dict.return_value.contains.side_effect = lambda k: k == option
                self.assertEqual(CalendarPane.on_command_line(pane, None, args), 0)
                getattr(pane.quick, method).assert_called_once()
                pane.activate_pane.assert_not_called()

    def test_idle_release_unrealizes_only_hidden_windows(self):
        hidden, visible = Mock(), Mock()
        hidden.get_visible.return_value = False
        visible.get_visible.return_value = True
        pane = SimpleNamespace(release_source=7, window=hidden,
                               quick=SimpleNamespace(window=visible, backdrop=None))
        with patch('calendar_pane.gc.collect'), patch('calendar_pane.ctypes.CDLL') as libc:
            CalendarPane.release_idle_memory(pane)
        hidden.unrealize.assert_called_once()
        visible.unrealize.assert_not_called()
        libc.return_value.malloc_trim.assert_called_once_with(0)
        self.assertEqual(pane.release_source, 0)
