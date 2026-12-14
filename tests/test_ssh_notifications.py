import unittest
from unittest.mock import patch

from ssh_notifications import notification, send_notification


class NotificationTests(unittest.TestCase):
    def entry(self, message, **extra):
        return dict({'_COMM': 'sshd-session', '_UID': '0', 'MESSAGE': message}, **extra)

    def test_success_and_failure_include_user_and_source(self):
        for message, title in (
                ('Accepted publickey for test-user from 192.0.2.4 port 54321 ssh2', 'SSH login successful'),
                ('Failed password for invalid user root from 2001:db8::4 port 54321 ssh2', 'SSH login failed')):
            result = notification(self.entry(message))
            self.assertEqual(result[0], title)
            self.assertIn('from', result[1])

    def test_ignore_untrusted_and_unrelated_logs(self):
        self.assertIsNone(notification(self.entry('Accepted password for root', _UID='1000')))
        self.assertIsNone(notification(self.entry('Connection closed by 192.0.2.4')))
        self.assertIsNone(notification({'SYSLOG_IDENTIFIER': 'sshd', 'MESSAGE': 'Failed password for root'}))
        self.assertIsNone(notification(self.entry(['bad'])))
        self.assertIsNone(notification([]))

    def test_remote_text_is_escaped_and_passed_without_shell(self):
        with patch('ssh_notifications.subprocess.run') as run:
            send_notification(self.entry('Failed password for <b>root</b> from 192.0.2.4'))
        args = run.call_args.args[0]
        self.assertIn('&lt;b&gt;', args[-1])
        self.assertNotIn('shell', run.call_args.kwargs)


if __name__ == '__main__':
    unittest.main()
