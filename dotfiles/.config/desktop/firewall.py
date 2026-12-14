"""Firewall: ufw with safe defaults (`floral firewall on|off|status`, doctor's Firewall row).

Incoming connections are refused and outgoing ones allowed, so nothing on the network
can reach a service you started by accident. When sshd is running, SSH stays reachable
(rate-limited) so turning the firewall on never locks you out of a remote session.
Reading the state needs no root: ufw.service and /etc/ufw/ufw.conf are world-readable.
"""
from pathlib import Path
import re
import shutil

CONF = Path('/etc/ufw/ufw.conf')
# Other firewall front ends; two at once fight over the same netfilter rules.
OTHERS = ('firewalld.service', 'nftables.service', 'iptables.service', 'ip6tables.service')


def enabled_in_conf(conf=CONF):
    try:
        return bool(re.search(r'^\s*ENABLED\s*=\s*yes\b', Path(conf).read_text(), re.M))
    except OSError:
        return False


def active(read, unit):
    return read('systemctl', 'is-active', unit).strip() == 'active'


def state(read, which=shutil.which, conf=CONF):
    """{'installed', 'on', 'others': [active rival units], 'ssh': sshd running}."""
    return dict(installed=bool(which('ufw')),
                on=enabled_in_conf(conf) and active(read, 'ufw.service'),
                others=[unit for unit in OTHERS if active(read, unit)],
                ssh=active(read, 'sshd.service'))


def on_commands(current):
    steps = [] if current['installed'] else ['sudo pacman -S --needed ufw']
    steps += ['sudo ufw default deny incoming', 'sudo ufw default allow outgoing']
    if current['ssh']:
        steps.append('sudo ufw limit ssh')
    steps += ['sudo ufw --force enable', 'sudo systemctl enable --now ufw.service']
    return steps


def off_commands():
    return ['sudo ufw disable', 'sudo systemctl disable --now ufw.service']


def doctor_check(read, which=shutil.which, conf=CONF):
    current = state(read, which, conf)
    if current['on']:
        return dict(name='Firewall', status='pass', suggestion='', fix='',
                    detail='ufw is on: incoming connections are refused unless you allow them.')
    if current['others']:
        return dict(name='Firewall', status='pass', suggestion='', fix='',
                    detail='Another firewall is active: ' + ', '.join(current['others']) + '.')
    return dict(name='Firewall', status='warn', detail='No firewall is on; any service you start is reachable '
                'from the network you are on.',
                suggestion='Turn on ufw: it refuses incoming connections and allows outgoing ones.',
                fix='floral firewall on --yes')
