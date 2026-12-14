-- Programs started with the session. Shipped by Floral; put your own in hypr/custom/autostart.lua.

hl.on("hyprland.start", function()
    -- Push Wayland/session vars into systemd and D-Bus so portal, polkit and
    -- any D-Bus-activated service can find the running compositor.
    os.execute("systemctl --user import-environment WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE XDG_RUNTIME_DIR DBUS_SESSION_BUS_ADDRESS XDG_CURRENT_DESKTOP XDG_SESSION_TYPE DISPLAY")
    os.execute("dbus-update-activation-environment --systemd WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE XDG_CURRENT_DESKTOP XDG_SESSION_TYPE DISPLAY")

    -- Clipboard history, polkit agent, nm-applet and playerctld are systemd user units
    -- (systemd/user/), started with graphical-session.target and restarted if they crash.
    hl.exec_cmd("systemctl --user start swaync")
    hl.exec_cmd("systemctl --user start floral-launcher")
    hl.exec_cmd("hyprctl setcursor " .. (os.getenv("XCURSOR_THEME") or "Adwaita") .. " " .. (os.getenv("XCURSOR_SIZE") or "24"))
    hl.exec_cmd("theme-switch --restore &")
    hl.exec_cmd("systemctl --user start osd-server")
    -- Welcome to Floral: six key cards, only at the very first login (floral welcome shows it again).
    hl.exec_cmd("sleep 3 && /usr/bin/python " .. os.getenv("HOME") .. "/.config/hypr/welcome/welcome.py --first-run")
end)
