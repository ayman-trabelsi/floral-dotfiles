-- Battery saver and gaming mode: loaded last by hypr/floral.lua, so they override theme and
-- personal settings.
--
-- Battery saver:
-- Mode lives in ~/.local/state/floral/power-mode: "auto" (default: on while running on
-- battery), "on" or "off". hypr/scripts/power_mode.sh changes it and reloads Hyprland
-- whenever the result flips, so the full look comes back on AC without any restore logic.
local home = os.getenv("HOME") or "/tmp"
local state = (os.getenv("XDG_STATE_HOME") or (home .. "/.local/state")) .. "/floral/power-mode"

local function read_mode()
    local f = io.open(state, "r")
    if not f then return "auto" end
    local mode = (f:read("*l") or ""):match("^%s*(%a+)%s*$")
    f:close()
    if mode == "on" or mode == "off" then return mode end
    return "auto"
end

local mode = read_mode()
local saver = mode == "on"
if mode == "auto" then
    saver = os.execute(home .. "/.config/hypr/scripts/on_battery.sh") == true
end

if saver then
    hl.config({
        decoration = {
            blur = { enabled = false },
            shadow = { enabled = false },
        },
        animations = { enabled = false },
    })
end

-- Gaming mode: on while $XDG_RUNTIME_DIR/floral-gaming exists (until logout).
-- hypr/scripts/gaming_mode.sh (Super+Alt+G) creates or removes it and reloads Hyprland,
-- so turning it off brings back the theme's gaps, corners and effects by itself.
local runtime = os.getenv("XDG_RUNTIME_DIR") or "/tmp"
local gaming_file = io.open(runtime .. "/floral-gaming", "r")
if gaming_file then
    gaming_file:close()
    hl.config({
        general = { gaps_in = 0, gaps_out = 0 },
        decoration = {
            rounding = 0,
            blur = { enabled = false },
            shadow = { enabled = false },
        },
        animations = { enabled = false },
    })
end
