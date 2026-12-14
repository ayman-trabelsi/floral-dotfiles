#!/usr/bin/env bash
# cleanup_headless.sh
# Detects and removes stale virtual/headless monitors left behind by disconnected devices (e.g., Orbiscreen)

FORCE=0
if [[ "$1" == "--force" || "$1" == "-f" ]]; then
    FORCE=1
fi

python3 - <<EOF
import sys, json, subprocess

try:
    mons = json.loads(subprocess.check_output(["hyprctl", "monitors", "-j"]).decode())
except Exception as e:
    sys.exit(0)

# Check if orbiscreen is currently active
orbiscreen_running = subprocess.run(["pgrep", "-x", "orbiscreen"], capture_output=True).returncode == 0
force = ($FORCE == 1)

removed = []
for m in mons:
    name = m.get("name", "")
    backend = m.get("hardwareDetails", {}).get("backend", "")
    
    # Check if this monitor is a headless/virtual output
    is_headless = (backend == "headless" or name.startswith("HEADLESS") or "@" in name)
    
    if is_headless:
        # If forced OR orbiscreen daemon is stopped, clean it up
        if force or not orbiscreen_running:
            res = subprocess.run(["hyprctl", "output", "remove", name], capture_output=True, text=True)
            if "ok" in res.stdout:
                removed.append(name)
            else:
                # Fallback to destroy if remove fails
                subprocess.run(["hyprctl", "output", "destroy", name], capture_output=True)
                removed.append(name)

if removed:
    msg = f"Removed disconnected display(s): {', '.join(removed)}"
    print(msg)
    subprocess.run(["notify-send", "-a", "Hyprland", "Display Cleanup", msg])
else:
    if force:
        subprocess.run(["notify-send", "-a", "Hyprland", "Display Cleanup", "No stale displays found"])
EOF

