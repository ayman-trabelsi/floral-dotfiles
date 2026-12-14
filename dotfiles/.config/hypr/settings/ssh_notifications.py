"""Notify the current desktop about new SSH authentication events."""
import html
import json
import re
import subprocess
import sys

SSH_COMMS = ('sshd', 'sshd-session', 'sshd-auth')


def notification(entry):
    if not isinstance(entry, dict) or entry.get('_UID') != '0' or entry.get('_COMM') not in SSH_COMMS:
        return None
    message = entry.get('MESSAGE')
    if not isinstance(message, str):
        return None
    if re.match(r'^Accepted \S+ for ', message):
        title = 'SSH login successful'
    elif re.match(r'^Failed \S+ for ', message):
        title = 'SSH login failed'
    elif re.match(r'^Invalid user ', message):
        title = 'SSH invalid user attempt'
    else:
        return None
    body = html.escape(''.join(c for c in message if c.isprintable())[:500])
    return title, body


def send_notification(entry):
    event = notification(entry)
    if event:
        subprocess.run(['notify-send', '--app-name=SSH Security', '--icon=security-high-symbolic',
                        '--urgency=critical', '--', *event], check=True, timeout=10)


def main():
    # Fail visibly instead of running a monitor that cannot read the system journal.
    probe = subprocess.run(['journalctl', '--system', '-n', '0', '--no-pager', '-o', 'json'],
                           text=True, capture_output=True, timeout=15)
    if probe.returncode or probe.stderr.strip():
        print(probe.stderr or 'Cannot read the system journal.', file=sys.stderr)
        return 1
    args = ['journalctl', '--system', '--follow', '--lines=0', '--no-pager', '--output=json',
            '_UID=0', '_COMM=sshd', '_COMM=sshd-session', '_COMM=sshd-auth']
    with subprocess.Popen(args, stdout=subprocess.PIPE, text=True) as journal:
        try:
            for line in journal.stdout:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                try:
                    send_notification(entry)
                except (OSError, subprocess.SubprocessError) as error:
                    print('SSH notification delivery failed: ' + str(error), file=sys.stderr, flush=True)
            return journal.wait() or 1
        finally:
            journal.terminate()


if __name__ == '__main__':
    sys.exit(main())
