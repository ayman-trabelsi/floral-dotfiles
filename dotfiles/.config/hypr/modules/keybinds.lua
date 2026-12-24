-- Key and mouse bindings. Shipped by Floral: change or turn off a key in Settings › Keys
-- (saved in hypr/custom/keys.lua), or add your own binds in hypr/custom/keybinds.lua.
local home = os.getenv("HOME") or "/tmp"

-- Apps come from the floral table (hypr/floral.lua); change them in hypr/custom/apps.lua.
local mainMod = floral.mod
local terminal = floral.terminal
local browser = floral.browser
local fileManager = floral.file_manager
local menu = floral.menu

-- key(id, label, combo, action[, options]) binds a shortcut that Settings › Keys can change or
-- turn off. Those choices live in hypr/custom/keys.lua (floral.keys), so updates keep them.
-- The label is what Settings and the Super+/ cheat sheet show. Plain hl.bind lines are fixed.
local choices = floral.keys or {}
local changed, off = choices.change or {}, choices.off or {}
local function key(id, label, combo, action, options)
    if off[id] then return end
    combo = changed[id] or combo:gsub("^SUPER", mainMod)
    if options then hl.bind(combo, action, options) else hl.bind(combo, action) end
end

-- Applications
key("terminal", "Open a terminal", "SUPER + RETURN", hl.dsp.exec_cmd(terminal))
key("terminal-floating", "Open a floating terminal", "SUPER + SHIFT + RETURN", hl.dsp.exec_cmd(terminal .. " --class floating-terminal"))
key("launcher", "App launcher", "SUPER + SPACE", hl.dsp.exec_cmd(menu))
key("search", "Search apps, files, emoji and sums", "SUPER + SHIFT + SPACE", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/launcher_tools.sh search"))
key("calculator", "Calculator", "SUPER + EQUAL", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/launcher_tools.sh calc"))
key("emoji", "Emoji picker", "SUPER + PERIOD", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/launcher_tools.sh emoji"))
local ai = "FLORAL_TERMINAL=" .. terminal .. " " .. home .. "/.config/hypr/scripts/ai_cli.sh"
key("ai", "Open an AI assistant", "SUPER + A", hl.dsp.exec_cmd(ai))
key("ai-claude", "Claude Code", "SUPER + ALT + C", hl.dsp.exec_cmd(ai .. " claude"))
key("ai-claude-local", "Claude Code on the local model", "SUPER + ALT + SHIFT + C", hl.dsp.exec_cmd(ai .. " claude local"))
key("ai-codex", "Codex", "SUPER + ALT + X", hl.dsp.exec_cmd(ai .. " codex"))
key("ai-codex-local", "Codex on the local model", "SUPER + ALT + SHIFT + X", hl.dsp.exec_cmd(ai .. " codex local"))
key("ai-gemini", "Gemini CLI", "SUPER + ALT + I", hl.dsp.exec_cmd(ai .. " gemini"))
key("settings", "Floral Settings", "SUPER + COMMA", hl.dsp.exec_cmd('"' .. home .. '/.config/desktop/floral" settings'))
key("files", "File manager", "SUPER + E", hl.dsp.exec_cmd(fileManager))
key("browser", "Web browser", "SUPER + B", hl.dsp.exec_cmd(browser))
key("clipboard", "Clipboard history", "SUPER + C", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/clipboard_manager.sh"))
key("notes", "Sticky notes", "SUPER + N", hl.dsp.exec_cmd("xpad -t"))
key("appearance", "Appearance settings", "SUPER + P", hl.dsp.exec_cmd('"' .. home .. '/.config/desktop/floral" settings Appearance'))

-- Floral tools
key("cheatsheet", "Show all shortcuts", "SUPER + SLASH", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/keybinds_cheatsheet.sh"))
key("floral-menu", "Floral menu", "SUPER + ALT + SPACE", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/floral_menu.sh"))
key("record", "Record the screen", "SUPER + ALT + R", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/screen_record.sh"))
key("remove-headless", "Remove virtual displays", "SUPER + ALT + D", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/cleanup_headless.sh --force"))

-- Windows and session
key("close", "Close window", "SUPER + Q", hl.dsp.window.close())
key("float", "Float or tile window", "SUPER + V", hl.dsp.window.float({ action = "toggle" }))
key("fullscreen", "Full screen", "SUPER + F", hl.dsp.window.fullscreen())
key("split", "Switch split direction", "SUPER + T", hl.dsp.layout("togglesplit"))
key("pseudo", "Pseudo-tile window", "SUPER + Y", hl.dsp.window.pseudo())
key("lock", "Lock the screen", "SUPER + L", hl.dsp.exec_cmd("pidof hyprlock || hyprlock"))  -- lock now (Super+Right focuses right)
key("session-menu", "Session menu", "SUPER + ESCAPE", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/wlogout.sh"))
key("exit", "Leave Hyprland", "SUPER + SHIFT + M", hl.dsp.exit())

-- Screenshots
-- hypr/scripts/screenshot.sh saves to HYPRSHOT_DIR (set in ~/.config/uwsm/env-hyprland).
local shot = home .. "/.config/hypr/scripts/screenshot.sh"
key("shot-screen", "Screenshot of the screen", "PRINT", hl.dsp.exec_cmd(shot .. " screen"))
key("shot-area", "Screenshot of an area", "SHIFT + PRINT", hl.dsp.exec_cmd(shot .. " area"))
key("shot-window", "Screenshot of a window", "ALT + PRINT", hl.dsp.exec_cmd(shot .. " window"))
key("copy-area", "Copy an area", "CTRL + PRINT", hl.dsp.exec_cmd(shot .. " area copy"))
key("copy-screen", "Copy the screen", "SUPER + PRINT", hl.dsp.exec_cmd(shot .. " screen copy"))
key("annotate", "Annotate an area", "SUPER + SHIFT + A", hl.dsp.exec_cmd(shot .. " annotate"))

-- Desktop tools
key("color-picker", "Pick a color", "SUPER + SHIFT + C", hl.dsp.exec_cmd("hyprpicker -a"))                                -- color picker → clipboard
key("night-light", "Night light", "SUPER + SHIFT + N", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/night_light.sh toggle"))  -- warmth: Settings › Power
key("gaming", "Gaming mode on or off", "SUPER + ALT + G", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/gaming_mode.sh"))  -- no effects, gaps or idle lock

-- Switching windows
key("window-switcher", "Window switcher", "ALT + TAB", hl.dsp.exec_cmd(home .. "/.config/hypr/switcher/switcher.py next"))
key("window-switcher-back", "Window switcher, backwards", "ALT + SHIFT + TAB", hl.dsp.exec_cmd(home .. "/.config/hypr/switcher/switcher.py prev"))

hl.bind(mainMod .. " + left",  hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + up",    hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + down",  hl.dsp.focus({ direction = "down" }))

hl.bind(mainMod .. " + h", hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + k", hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + j", hl.dsp.focus({ direction = "down" }))

-- Window Movement
hl.bind(mainMod .. " + SHIFT + left",  hl.dsp.window.move({ direction = "left" }))
hl.bind(mainMod .. " + SHIFT + right", hl.dsp.window.move({ direction = "right" }))
hl.bind(mainMod .. " + SHIFT + up",    hl.dsp.window.move({ direction = "up" }))
hl.bind(mainMod .. " + SHIFT + down",  hl.dsp.window.move({ direction = "down" }))

hl.bind(mainMod .. " + SHIFT + h", hl.dsp.window.move({ direction = "left" }))
hl.bind(mainMod .. " + SHIFT + l", hl.dsp.window.move({ direction = "right" }))
hl.bind(mainMod .. " + SHIFT + k", hl.dsp.window.move({ direction = "up" }))
hl.bind(mainMod .. " + SHIFT + j", hl.dsp.window.move({ direction = "down" }))

-- Window Resizing
hl.bind(mainMod .. " + CTRL + left",  hl.dsp.window.resize({ x = -30, y = 0 }), { repeating = true })
hl.bind(mainMod .. " + CTRL + right", hl.dsp.window.resize({ x = 30, y = 0 }),  { repeating = true })
hl.bind(mainMod .. " + CTRL + up",    hl.dsp.window.resize({ x = 0, y = -30 }), { repeating = true })
hl.bind(mainMod .. " + CTRL + down",  hl.dsp.window.resize({ x = 0, y = 30 }),  { repeating = true })

hl.bind(mainMod .. " + CTRL + h", hl.dsp.window.resize({ x = -30, y = 0 }), { repeating = true })
hl.bind(mainMod .. " + CTRL + l", hl.dsp.window.resize({ x = 30, y = 0 }),  { repeating = true })
hl.bind(mainMod .. " + CTRL + k", hl.dsp.window.resize({ x = 0, y = -30 }), { repeating = true })
hl.bind(mainMod .. " + CTRL + j", hl.dsp.window.resize({ x = 0, y = 30 }),  { repeating = true })

-- Mouse binds
hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Workspaces (keycodes 10-19: the number row on any layout, AZERTY included)
for i = 1, 10 do
    local code = 9 + i
    hl.bind(mainMod .. " + code:" .. code, hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + code:" .. code, hl.dsp.window.move({ workspace = i }))
end

-- Move a window to a workspace without following it (Super+Ctrl+number row)
for i = 1, 10 do
    hl.bind(mainMod .. " + CTRL + code:" .. (9 + i), hl.dsp.window.move({ workspace = i, follow = false }))
end

-- Back and forth
key("last-workspace", "Last workspace", "SUPER + TAB", hl.dsp.focus({ workspace = "previous" }))     -- last workspace
key("urgent-window", "Urgent or last window", "SUPER + U", hl.dsp.focus({ urgent_or_last = true }))       -- urgent or last window

-- Tab groups and pinning
key("group", "Make or break a tab group", "SUPER + G", hl.dsp.group.toggle())                   -- make/break a tab group
key("group-next", "Next tab in group", "SUPER + ALT + right", hl.dsp.group.next())                     -- next tab in group
key("group-prev", "Previous tab in group", "SUPER + ALT + left", hl.dsp.group.prev())                     -- previous tab in group
key("pin", "Pin window to every workspace", "SUPER + SHIFT + P", hl.dsp.window.pin({ action = "toggle" }))  -- keep floating window on every workspace

-- Touchpad: three-finger horizontal swipe switches workspace
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })

-- Scratchpad
key("scratchpad", "Show the scratchpad", "SUPER + S", hl.dsp.workspace.toggle_special("magic"))
key("scratchpad-move", "Move window to the scratchpad", "SUPER + SHIFT + S", hl.dsp.window.move({ workspace = "special:magic" }))

-- Workspace scroll
hl.bind(mainMod .. " + mouse_up",   hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mainMod .. " + mouse_down", hl.dsp.focus({ workspace = "e-1" }))

-- Multimedia keys
hl.bind("XF86Calculator", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/launcher_tools.sh calc"))
local osd = home .. "/.config/osd/osd-ctl"
hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd(osd .. " volume-up"),       { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd(osd .. " volume-down"),     { locked = true, repeating = true })
hl.bind("XF86AudioMute",        hl.dsp.exec_cmd(osd .. " volume-mute"),     { locked = true })
hl.bind("XF86AudioMicMute",     hl.dsp.exec_cmd(osd .. " mic-mute"),        { locked = true })
hl.bind("XF86MonBrightnessUp",  hl.dsp.exec_cmd(osd .. " brightness-up"),   { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown",hl.dsp.exec_cmd(osd .. " brightness-down"), { locked = true, repeating = true })
-- Lid: panel off when closed, back on when opened. Normally logind suspends anyway; this matters when the
-- stay-awake toggle (swaync) blocks lid suspend, so the screen doesn't stay lit inside the closed lid.
hl.bind("switch:on:Lid Switch",  hl.dsp.dpms("off"), { locked = true })
hl.bind("switch:off:Lid Switch", hl.dsp.dpms("on"),  { locked = true })

hl.bind("XF86AudioNext",  hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/playerctl_action.sh next"),       { locked = true })
hl.bind("XF86AudioPause", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/playerctl_action.sh play-pause"), { locked = true })
hl.bind("XF86AudioPlay",  hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/playerctl_action.sh play-pause"), { locked = true })
hl.bind("XF86AudioPrev",  hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/playerctl_action.sh previous"),   { locked = true })

-- Theme
local gallery = home .. "/.config/hypr/gallery/gallery.py"
key("theme", "Change theme", "SUPER + SHIFT + T", hl.dsp.exec_cmd(gallery .. " themes"))
key("wallpaper", "Change wallpaper", "SUPER + SHIFT + W", hl.dsp.exec_cmd(gallery .. " wallpapers"))
key("bar-layout", "Change top bar layout", "SUPER + SHIFT + B", hl.dsp.exec_cmd(gallery .. " bars"))
key("peek-desktop", "Peek at the desktop and widgets", "SUPER + D", hl.dsp.exec_cmd(home .. "/.config/hypr/scripts/peek_desktop.sh"))

-- Shortcuts you added in Settings › Keys: each runs a command.
for _, extra in ipairs(choices.add or {}) do
    if type(extra.keys) == "string" and type(extra.command) == "string" then
        hl.bind(extra.keys, hl.dsp.exec_cmd(extra.command))
    end
end
