import json
import unittest
from unittest.mock import patch

from security import classify, parse_events, snapshot, parse_ssh_connections, ssh_connections


class SecurityTests(unittest.TestCase):
    def test_connections_group_devices_and_match_terminal_logins(self):
        sockets = ('0 0 192.0.2.10:22 192.0.2.20:58784\n'
                   '0 0 192.0.2.10:22 192.0.2.20:58785\n'
                   '0 0 192.0.2.10:50000 1.1.1.1:443\n')
        sessions = 'test-user pts/0 2026-11-27 16:01 (192.0.2.20)\n'
        devices = parse_ssh_connections(sockets, sessions, {22})
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]['ip'], '192.0.2.20')
        self.assertEqual(devices[0]['connections'], 2)
        self.assertIn('test-user · pts/0 · since 2026-11-27 16:01', devices[0]['sessions'])

    def test_ipv6_custom_ports_and_connections_without_a_terminal(self):
        devices = parse_ssh_connections('0 0 [::1]:2222 [2001:db8::1]:1234\n', '', {2222})
        self.assertEqual(devices[0]['ip'], '2001:db8::1')
        self.assertEqual(devices[0]['sessions'], [])
        self.assertEqual(parse_ssh_connections('bad line\n', '', {22}), [])

    def test_connection_read_failure_is_reported(self):
        with patch('security.shutil.which', return_value='/usr/bin/sshd'), \
                patch('security.command', return_value=(1, '', 'Access denied')):
            result = ssh_connections()
        self.assertEqual(result['error'], 'Access denied')
        self.assertEqual(result['devices'], [])

    def test_no_ssh_server_is_said_plainly(self):
        with patch('security.shutil.which', return_value=None), patch('security.command') as run:
            result = ssh_connections()
        run.assert_not_called()
        self.assertEqual(result['devices'], [])
        self.assertNotIn('Errno', result['error'])
        self.assertIn('No SSH server', result['error'])

    def test_only_trusted_sources_count(self):
        self.assertIsNone(classify({'SYSLOG_IDENTIFIER': 'sshd', 'MESSAGE': 'Failed password for root'}))
        self.assertEqual(classify({'_COMM': 'sshd', 'MESSAGE': 'Failed password for root'}), 'Login failure')
        self.assertIsNone(classify({'_COMM': 'sshd', 'MESSAGE': 'Accepted publickey for user'}))

    def test_firewall_blocks_are_not_labelled_attacks(self):
        self.assertEqual(classify({'_TRANSPORT': 'kernel', 'MESSAGE': '[UFW BLOCK] SRC=1.2.3.4'}), 'Firewall block')

    def test_bans_and_malformed_messages(self):
        entry = {'_SYSTEMD_UNIT': 'fail2ban.service', 'MESSAGE': '[sshd] Ban 1.2.3.4', '__REALTIME_TIMESTAMP': '0'}
        events = parse_events('bad json\n' + json.dumps(entry))
        self.assertEqual(events[0]['kind'], 'IP banned')
        self.assertEqual(parse_events('[1,2]\n' + json.dumps({'MESSAGE': [1,2]})), [])

    def test_unreadable_journal_is_not_empty_success(self):
        with patch('security.command', return_value=(1, '', 'Permission denied')):
            data = snapshot()
        self.assertTrue(data['journal_error'])
        self.assertEqual(data['events'], [])
        self.assertEqual(data['services']['ufw'], 'Unavailable')


if __name__ == '__main__':
    unittest.main()
