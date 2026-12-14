"""Security cards using the existing native Settings controls."""
from gi.repository import Gtk
from backend import ROOT, run


class SecurityPage:
    def build_security(self, data):
        self.label('Review protection and recent security events. Refresh to read the latest status.', 'muted')
        self.section('Connected devices')
        connections = data['ssh_connections']
        devices = connections['devices']
        count = sum(device['connections'] for device in devices)
        address_count = f"{len(devices)} " + ('address' if len(devices) == 1 else 'addresses')
        connection_count = f"{count} " + ('connection' if count == 1 else 'connections')
        self.row('Active SSH connections',
                 'Established connections to configured SSH ports, grouped by source IP. Use Refresh to update.',
                 Gtk.Label(label=f'{address_count} · {connection_count}'))
        if connections['error']:
            self.label(connections['error'], 'muted')
        elif not devices:
            self.label('No active SSH connections.', 'muted')
        for device in devices:
            detail = '\n'.join(device['sessions']) or 'No terminal login reported. This may be a connection awaiting authentication, a command, or a tunnel.'
            count = device['connections']
            self.row(device['ip'], detail, Gtk.Label(label=f'{count} ' + ('connection' if count == 1 else 'connections')))
        self.section('Protection')
        for unit, title, detail in (
                ('ufw', 'Firewall', 'UFW service status. Firewall blocks can be ordinary network traffic.'),
                ('sshd', 'SSH access', 'Remote login service. An active service allows SSH connections.'),
                ('fail2ban', 'SSH attack protection', 'Fail2ban detects repeated failed SSH logins and temporarily bans source IPs.')):
            status = data['services'][unit]
            if unit == 'fail2ban' and not data['installed']:
                status = 'Not installed'
            self.row(title, detail, Gtk.Label(label=status))
        self.button('Set up Fail2ban', 'Install and enable SSH protection in a terminal. Administrator authentication is required.',
                    'Install protection', ['kitty', '--', 'bash', str(ROOT / 'setup-security.sh')])
        self.section('SSH notifications')
        def set_notifications(enabled):
            run('systemctl', '--user', 'enable' if enabled else 'disable', '--now', 'ssh-notifications.service')
        self.toggle('SSH login notifications',
                    'Desktop alerts for failed authentication, invalid users and successful SSH logins while your desktop session is running.',
                    data['notifications'], set_notifications)
        self.section('Recent security events')
        self.label('Last 24 hours, newest first: up to 60 events from the latest 3,000 matching journal records. Failed logins can include typing mistakes. This is not a full network intrusion detector.', 'muted')
        if data['journal_error']:
            self.label('Log access warning: ' + data['journal_error'][:500], 'muted')
        if not data['events']:
            self.label('No matching events in the readable records. This does not confirm that no attempts occurred.', 'muted')
        for event in data['events']:
            self.row(event['kind'], event['message'], Gtk.Label(label=event['time']))
