"""floral firewall on: SSH stays reachable on the port it really uses, or nothing changes."""
import unittest

import firewall


def reader(active=(), enabled=(), sshd_t='', listen=None, ss=''):
    def read(*args):
        args = list(args)
        if args[:2] == ['systemctl', 'is-active']:
            return 'active\n' if args[2] in active else 'inactive\n'
        if args[:2] == ['systemctl', 'is-enabled']:
            return 'enabled\n' if args[2] in enabled else 'disabled\n'
        if args[:2] == ['systemctl', 'show']:
            return (listen or {}).get(args[-1], '')
        if args[:4] == ['sudo', '-n', 'sshd', '-T']:
            return sshd_t
        if args[0] == 'ss':
            return ss
        return ''
    return read


def ports(read, chosen=()):
    current = firewall.state(read, which=lambda name: '/usr/bin/ufw', conf='/nonexistent')
    return firewall.ssh_ports(read, current, chosen)


LISTEN = 'LISTEN 0 128 0.0.0.0:{0} 0.0.0.0:*\nLISTEN 0 128 [::]:{0} [::]:*\n'


class SshPortTests(unittest.TestCase):
    def test_no_ssh_means_no_rule(self):
        self.assertEqual(ports(reader()), [])
        steps = firewall.on_commands(dict(installed=True), [])
        self.assertNotIn('limit', ' '.join(steps))

    def test_standard_sshd(self):
        read = reader(active={'sshd.service'}, sshd_t='port 22\naddressfamily any\n', ss=LISTEN.format(22))
        self.assertEqual(ports(read), [22])
        self.assertIn('sudo ufw limit 22/tcp', firewall.on_commands(dict(installed=True), [22]))

    def test_custom_port_from_the_running_configuration(self):
        read = reader(active={'sshd.service'}, sshd_t='port 2222\n', ss=LISTEN.format(2222))
        self.assertEqual(ports(read), [2222])
        steps = firewall.on_commands(dict(installed=True), ports(read))
        self.assertIn('sudo ufw limit 2222/tcp', steps)
        self.assertNotIn('sudo ufw limit ssh', steps)
        # The rule comes before the policy is switched on.
        self.assertLess(steps.index('sudo ufw limit 2222/tcp'), steps.index('sudo ufw --force enable'))

    def test_socket_activation_uses_the_socket_port(self):
        read = reader(active={'sshd.socket'}, listen={'sshd.socket': '[::]:2200 (Stream)\n'},
                      ss='LISTEN 0 4096 *:2200 *:*\n')
        self.assertEqual(ports(read), [2200])

    def test_an_unresolved_port_changes_nothing(self):
        with self.assertRaises(firewall.FirewallError):
            ports(reader(active={'sshd.service'}, sshd_t=''))  # sudo -n sshd -T refused

    def test_a_port_nothing_listens_on_changes_nothing(self):
        with self.assertRaises(firewall.FirewallError):
            ports(reader(active={'sshd.service'}, sshd_t='port 2222\n', ss=LISTEN.format(22)))
        with self.assertRaises(firewall.FirewallError):
            ports(reader(active={'sshd.service'}, sshd_t='port 22\n', ss=''))  # ss missing: unverified

    def test_enabled_but_stopped_sshd_keeps_its_configured_port(self):
        self.assertEqual(ports(reader(enabled={'sshd.service'}, sshd_t='port 2022\n')), [2022])

    def test_a_named_port_is_still_checked_against_the_listener(self):
        read = reader(active={'sshd.service'}, ss=LISTEN.format(2222))
        self.assertEqual(ports(read, [2222]), [2222])
        with self.assertRaises(firewall.FirewallError):
            ports(read, [2223])


if __name__ == '__main__':
    unittest.main()
