"""Read-only security status and bounded journal events; never invoke a shell."""
from datetime import datetime
import ipaddress
import json
import re
import shutil
import subprocess


def command(*args):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=15)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, '', str(error)


def classify(entry):
    message = entry.get('MESSAGE', '')
    if not isinstance(message, str):
        return None
    comm = entry.get('_COMM', '')
    if comm in ('sshd', 'sshd-session', 'sshd-auth') and entry.get('_UID') == '0' and message.startswith('Accepted '):
        return 'SSH login successful'
    if entry.get('_TRANSPORT') == 'kernel' and '[UFW BLOCK]' in message:
        return 'Firewall block'
    if entry.get('_SYSTEMD_UNIT') == 'fail2ban.service' and re.search(r'\bBan\s+\S+', message):
        return 'IP banned'
    if comm in ('sshd', 'sshd-session', 'sshd-auth', 'sudo', 'login', 'hyprlock') and re.search(
            r'Failed password|authentication failure|maximum authentication attempts|Invalid user', message, re.I):
        return 'Login failure'
    return None


def parse_events(raw):
    events = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
            if not isinstance(entry, dict):
                continue
            kind = classify(entry)
            if not kind:
                continue
            try:
                stamp = datetime.fromtimestamp(int(entry.get('__REALTIME_TIMESTAMP', 0)) / 1000000).strftime('%b %d %H:%M:%S')
            except (TypeError, ValueError, OverflowError, OSError):
                stamp = 'Unknown time'
            # Plain text only; strip control characters from untrusted log messages.
            message = ''.join(c for c in entry['MESSAGE'] if c.isprintable())[:400]
            events.append({'kind': kind, 'time': stamp, 'message': message})
        except (ValueError, TypeError):
            continue
    return list(reversed(events))[:60]


def parse_ssh_connections(sockets, logins, ports):
    devices = {}
    for line in sockets.splitlines():
        fields = line.split()
        if len(fields) < 4:
            continue
        try:
            local_port = int(fields[2].rsplit(':', 1)[1])
            remote = fields[3].rsplit(':', 1)[0].strip('[]')
            address = ipaddress.ip_address(remote)
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                address = address.ipv4_mapped
            remote = str(address)
        except (ValueError, IndexError):
            continue
        if local_port not in ports:
            continue
        device = devices.setdefault(remote, {'ip': remote, 'connections': 0, 'sessions': []})
        device['connections'] += 1
    for line in logins.splitlines():
        fields = line.split()
        if len(fields) < 5:
            continue
        try:
            address = ipaddress.ip_address(fields[-1].strip('()'))
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                address = address.ipv4_mapped
        except ValueError:
            continue
        if str(address) in devices:
            devices[str(address)]['sessions'].append(
                f'{fields[0]} · {fields[1]} · since {fields[2]} {fields[3]}')
    return sorted(devices.values(), key=lambda device: device['ip'])


def ssh_connections():
    if not shutil.which('sshd'):
        return {'devices': [], 'error': 'No SSH server is installed, so nobody can log in from another computer.'}
    code, config, error = command('sshd', '-G')
    ports = {int(match) for match in re.findall(r'^port\s+(\d+)\s*$', config, re.I | re.M)}
    if code or not ports:
        return {'devices': [], 'error': error or 'Could not read configured SSH ports.'}
    code, sockets, error = command('ss', '-Htn', 'state', 'established')
    if code:
        return {'devices': [], 'error': error or 'Could not read active connections.'}
    code, logins, error = command('who')
    return {'devices': parse_ssh_connections(sockets, logins if not code else '', ports),
            'error': ('Terminal session details unavailable: ' + error) if code else ''}


def snapshot():
    services = {}
    for unit in ('sshd', 'ufw', 'fail2ban'):
        code, out, err = command('systemctl', 'is-active', unit + '.service')
        services[unit] = 'Active' if code == 0 and out == 'active' else (
            out.capitalize() if out in ('inactive', 'failed', 'activating', 'deactivating', 'unknown') else 'Unavailable')
    code, out, err = command('journalctl', '--system', '--since', '24 hours ago', '--no-pager',
                             '-n', '3000', '-o', 'json',
                             '_COMM=sshd', '+', '_COMM=sshd-session', '+', '_COMM=sshd-auth', '+', '_COMM=sudo', '+',
                             '_COMM=login', '+', '_COMM=hyprlock', '+',
                             '_SYSTEMD_UNIT=fail2ban.service', '+', '_TRANSPORT=kernel')
    # journalctl can succeed while warning that the system journal is hidden.
    error = (err or 'System journal could not be read.') if code else err
    _, monitor, _ = command('systemctl', '--user', 'is-active', 'ssh-notifications.service')
    return {'services': services, 'installed': bool(shutil.which('fail2ban-client')),
            'notifications': monitor == 'active',
            'ssh_connections': ssh_connections(),
            'events': parse_events(out) if not code else [], 'journal_error': error}
