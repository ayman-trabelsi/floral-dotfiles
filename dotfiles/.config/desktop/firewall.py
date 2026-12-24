"""Firewall: ufw with safe defaults (`floral firewall on|off|status`, doctor's Firewall row).

Incoming connections are refused and outgoing ones allowed, so nothing on the network
can reach a service you started by accident. The installer only does this when asked
(install.sh --firewall), through the same `floral firewall on`.

SSH stays reachable (rate-limited) on the port it really uses: the port comes from
`sshd -T` (the configuration sshd runs with) or from the Listen= lines of an active
ssh socket unit (socket activation), and `ss` must show something listening there.
When SSH is running or enabled but its port cannot be confirmed, nothing is changed.
Reading the state needs no root: ufw.service and /etc/ufw/ufw.conf are world-readable.
"""
from pathlib import Path
import re
import shutil

CONF = Path('/etc/ufw/ufw.conf')
SSH_SOCKETS = ('sshd.socket', 'ssh.socket')


class FirewallError(Exception):
    """Turning the firewall on could lock out SSH, so nothing was changed."""


# Other firewall front ends; two at once fight over the same netfilter rules.
OTHERS = ('firewalld.service', 'nftables.service', 'iptables.service', 'ip6tables.service')


def enabled_in_conf(conf=CONF):
    try:
        return bool(re.search(r'^\s*ENABLED\s*=\s*yes\b', Path(conf).read_text(), re.M))
    except OSError:
        return False


def active(read, unit):
    return read('systemctl', 'is-active', unit).strip() == 'active'


def enabled(read, unit):
    return read('systemctl', 'is-enabled', unit).strip() == 'enabled'


def state(read, which=shutil.which, conf=CONF):
    """{'installed', 'on', 'others': [active rival units], 'ssh': sshd or an ssh socket running,
    'ssh_service', 'ssh_sockets', 'ssh_enabled'}."""
    sockets = [unit for unit in SSH_SOCKETS if active(read, unit)]
    service = active(read, 'sshd.service')
    return dict(installed=bool(which('ufw')),
                on=enabled_in_conf(conf) and active(read, 'ufw.service'),
                others=[unit for unit in OTHERS if active(read, unit)],
                ssh=service or bool(sockets), ssh_service=service, ssh_sockets=sockets,
                ssh_enabled=enabled(read, 'sshd.service') or any(enabled(read, u) for u in SSH_SOCKETS))


def _port(text):
    text = text.strip()
    if text.isdigit() and 0 < int(text) < 65536:
        return int(text)
    return None


def socket_ports(read, unit):
    """TCP ports a socket unit listens on: Listen= lines such as '[::]:2222 (Stream)'."""
    ports = set()
    for line in read('systemctl', 'show', '--property=Listen', '--value', unit).splitlines():
        address, _, kind = line.strip().partition(' ')
        if kind.strip('()') != 'Stream' or address.startswith('/'):
            continue
        port = _port(address.rpartition(':')[2] if ':' in address else address)
        if port:
            ports.add(port)
    return ports


def config_ports(read):
    """Ports from the configuration sshd really runs with (`sshd -T` needs root)."""
    ports = set()
    for line in read('sudo', '-n', 'sshd', '-T').splitlines():
        key, _, value = line.strip().partition(' ')
        if key == 'port' and _port(value):
            ports.add(_port(value))
        elif key == 'listenaddress' and value.rpartition(':')[2].isdigit():
            ports.add(_port(value.rpartition(':')[2]))
    return {p for p in ports if p}


def listening_ports(read):
    """TCP ports something listens on now (`ss -Hltn`, no root needed)."""
    ports = set()
    for line in read('ss', '-H', '-l', '-t', '-n').splitlines():
        fields = line.split()
        if len(fields) >= 4:
            port = _port(fields[3].rpartition(':')[2])
            if port:
                ports.add(port)
    return ports


def ssh_ports(read, current, chosen=()):
    """Ports that must stay open for SSH; [] when SSH is neither running nor enabled.

    Raises FirewallError when SSH is in use but the port cannot be confirmed: then the
    firewall must not change, or the next SSH connection could be refused."""
    chosen = {int(p) for p in chosen}
    running = current['ssh_service'] or bool(current['ssh_sockets'])
    if not (running or current['ssh_enabled'] or chosen):
        return []
    ports = set(chosen)
    sockets = [u for u in SSH_SOCKETS if u in current['ssh_sockets'] or enabled(read, u)]
    for unit in sockets:
        ports |= socket_ports(read, unit)  # socket activation: systemd listens, not sshd.conf's Port
    if not chosen and (current['ssh_service'] or (current['ssh_enabled'] and not sockets)):
        ports |= config_ports(read)
    if not ports:
        raise FirewallError('SSH is in use, but its port could not be read (sshd -T needs sudo). '
                            'Nothing was changed. Name it yourself: floral firewall on --ssh-port PORT')
    if running:
        listening = listening_ports(read)
        missing = sorted(p for p in ports if p not in listening)
        if missing:
            raise FirewallError('SSH should listen on port ' + ', '.join(map(str, missing)) + ', but nothing '
                                'listens there (checked with ss). Nothing was changed. Check sshd, or name '
                                'the right port: floral firewall on --ssh-port PORT')
    return sorted(ports)


def on_commands(current, ports=()):
    steps = [] if current['installed'] else ['sudo pacman -S --needed ufw']
    steps += ['sudo ufw default deny incoming', 'sudo ufw default allow outgoing']
    steps += [f'sudo ufw limit {port}/tcp' for port in ports]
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
