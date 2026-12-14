-- Monitors. Shipped by Floral; put your own changes in hypr/custom/monitors.lua.
local home = os.getenv("HOME") or "/tmp"

-- monitors.lua is written by nwg-displays (Settings -> Displays); it holds your own layout
pcall(dofile, home .. "/.config/hypr/monitors.lua")
-- Fallback for any display not listed there, including hotplugged ones
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1.0 })
