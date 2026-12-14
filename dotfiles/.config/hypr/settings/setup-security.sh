#!/usr/bin/env bash
# Interactive installer; run as the desktop user, never source this script.
set -euo pipefail
trap 'result=$?; if (( result != 0 )); then echo "Setup failed. Review the error above."; fi; read -r -p "Press Enter to close… " || true' EXIT
echo 'Install Fail2ban for SSH: 5 failures within 10 minutes triggers a 10-minute ban.'
echo 'Existing UFW rules and SSH settings are preserved.'
sudo pacman -S --needed fail2ban python-systemd nftables
# Support current OpenSSH's "Port" and older releases' "port" output.
# Also normalize terminal line endings before validating the numeric values.
ports=$(sudo /usr/bin/sshd -T | tr -d '\r' | awk 'tolower($1) == "port" {printf "%s%s", sep, $2; sep=","}')
if [[ ! $ports =~ ^[0-9]+(,[0-9]+)*$ ]]; then
    echo 'Could not determine SSH ports; no jail configuration was written.' >&2
    exit 1
fi
draft=$(mktemp)
trap 'rm -f "$draft"; read -r -p "Press Enter to close… " || true' EXIT
cat > "$draft" <<EOF
# Managed by Floral Settings. SSH ports detected at setup time.
[sshd]
enabled = true
backend = systemd
port = $ports
banaction = nftables-multiport
maxretry = 5
findtime = 10m
bantime = 10m
EOF
target=/etc/fail2ban/jail.d/dark-floral.local
if sudo test -e "$target"; then
    sudo cmp -s "$draft" "$target" || { echo "Existing $target differs; review it manually."; exit 1; }
else
    sudo install -m 644 "$draft" "$target"
fi
sudo fail2ban-client -t
sudo systemctl enable --now fail2ban
sudo fail2ban-client reload
sudo fail2ban-client status sshd
echo 'Protection is enabled. Refresh the Security page in Settings.'
