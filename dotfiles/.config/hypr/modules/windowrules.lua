-- Window and layer rules. Shipped by Floral; put your own rules in hypr/custom/windowrules.lua.

hl.window_rule({
    name = "chromeAtWP1",
    match = { class = "Google-chrome" },
    workspace = "1 silent",
})

hl.window_rule({
    name = "obsidianAtWP9",
    match = { class = "obsidian" },
    workspace = "9 silent",
})

hl.window_rule({
    name = "codeAtWP10",
    match = { class = "code-oss" },
    workspace = "10 silent",
})

hl.window_rule({
    name = "floatPavuAudioManager",
    match = { class = "org.pulseaudio.pavucontrol" },
    float = true,
    size = "monitor_w*0.55 monitor_h*0.60",
    center = true,
})

hl.window_rule({
    name = "floatThunar",
    match = { class = "[Tt]hunar" },
    float = true,
    size = "monitor_w*0.70 monitor_h*0.70",
    center = true,
})

hl.window_rule({
    name = "floatWaypaper",
    match = { class = "waypaper" },
    float = true,
    size = "monitor_w*0.65 monitor_h*0.65",
    center = true,
})

hl.window_rule({
    name = "floatBluetoothManager",
    match = { class = "blueman-manager" },
    float = true,
    size = "monitor_w*0.50 monitor_h*0.55",
    center = true,
})

hl.window_rule({
    name = "floatFeh",
    match = { class = "feh" },
    float = true,
    size = "monitor_w*0.50 monitor_h*0.50",
    center = true,
})

hl.window_rule({
    name = "floatXpad",
    match = { class = "xpad" },
    float = true,
    size = "monitor_w*0.30 monitor_h*0.40",
    center = true,
    opacity = "0.92 override",
})

hl.window_rule({
    name = "floatSpotify",
    match = { class = "[Ss]potify" },
    float = true,
    size = "monitor_w*0.80 monitor_h*0.80",
    center = true,
})

hl.window_rule({
    name = "floatKitty",
    match = { class = "(kitty|floating-terminal)" },
    suppress_event = "maximize",
    float = true,
    size = "monitor_w*0.60 monitor_h*0.68",
    center = true,
})

hl.window_rule({
    name = "darkFloralSettings",
    -- The main window only: its dialogs (Settings › Keys) keep their own size.
    match = { class = "dark-floral-settings", title = "^Settings$" },
    float = true,
    size = "monitor_w*0.57 monitor_h*0.75",
    center = true,
})

hl.layer_rule({ name = "rofi-blur", match = { namespace = "rofi" }, blur = true })
hl.layer_rule({ name = "nwg-drawer-blur", match = { namespace = "nwg-drawer" }, blur = true })
-- The launcher covers the screen with a faint veil; only the panel (opaque enough) is blurred.
hl.layer_rule({ name = "floral-launcher-blur", match = { namespace = "^floral-launcher$" }, blur = true, ignore_alpha = 0.3 })
hl.layer_rule({ name = "floral-launcher-popin", match = { namespace = "^floral-launcher$" }, animation = "popin 94%" })
hl.layer_rule({ name = "floral-menu-popin", match = { namespace = "^floral-menu$" }, animation = "popin 94%" })
hl.layer_rule({ name = "floral-menu-blur", match = { namespace = "^floral-menu$" }, blur = true, ignore_alpha = 0.5 })
hl.layer_rule({ name = "floral-cheatsheet-popin", match = { namespace = "^floral-cheatsheet$" }, animation = "popin 94%" })
hl.layer_rule({ name = "floral-cheatsheet-blur", match = { namespace = "^floral-cheatsheet$" }, blur = true, ignore_alpha = 0.5 })
hl.layer_rule({ name = "floral-display-popin", match = { namespace = "^floral-display$" }, animation = "popin 94%" })
hl.layer_rule({ name = "floral-display-blur", match = { namespace = "^floral-display$" }, blur = true, ignore_alpha = 0.5 })
hl.layer_rule({ name = "floral-gallery-popin", match = { namespace = "^floral-gallery$" }, animation = "popin 94%" })
hl.layer_rule({ name = "floral-gallery-blur", match = { namespace = "^floral-gallery$" }, blur = true, ignore_alpha = 0.5 })
hl.layer_rule({ name = "nwg-drawer-popin", match = { namespace = "^nwg-drawer$" }, animation = "popin 94%" })
-- Let the dock rise from the edge; keep its invisible hover target stationary.
hl.layer_rule({ name = "dock-edge-animation", match = { namespace = "^nwg-dock$" }, animation = "slide bottom" })
hl.layer_rule({ name = "dock-hotspot-no-animation", match = { namespace = "^hotspot$" }, no_anim = true })
hl.layer_rule({ name = "gtk-layer-shell-blur", match = { namespace = "gtk-layer-shell" }, blur = true })
hl.layer_rule({ name = "osd-overlay-blur", match = { namespace = "osd-overlay" }, blur = true })
-- Volume and brightness popups rise from the bottom edge and sink back.
hl.layer_rule({ name = "osd-overlay-slide", match = { namespace = "^osd-overlay$" }, animation = "slide bottom" })
