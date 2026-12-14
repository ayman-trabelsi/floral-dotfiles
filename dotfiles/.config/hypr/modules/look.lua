-- Gaps, borders, blur, shadows and layouts. Shipped by Floral; put your own changes in hypr/custom/look.lua.
-- UWSM exports the session environment from ~/.config/uwsm/env-hyprland, so there is no env module.

hl.config({
    general = {
        gaps_in = 6,
        gaps_out = 12,
        border_size = 2,
        col = {
            active_border = { colors = {"rgba(d98279ff)", "rgba(e89288ff)"}, angle = 45 },  -- replaced by design/hyprland.lua
            inactive_border = "rgba(252b31ff)",
        },
        resize_on_border = true,
        allow_tearing = false,
        layout = "dwindle",
    },
    decoration = {
        rounding = 10,
        active_opacity = 1.0,
        inactive_opacity = 1.0,
        shadow = {
            enabled = true,
            range = 12,
            render_power = 3,
            color = "rgba(1a1a1a4d)",
        },
        blur = {
            enabled = true,
            size = 3,
            passes = 1,
            vibrancy = 0.1696,
        },
    },
    dwindle = {
        preserve_split = true,
        force_split = 2,
    },
    master = {
        allow_small_split = true,
        special_scale_factor = 1,
        mfact = 0.6,
        new_status = "slave",
        new_on_top = false,
        new_on_active = "none",
        orientation = "left",
        smart_resizing = true,
        drop_at_cursor = true,
    },
    misc = {
        force_default_wallpaper = 0,
        disable_hyprland_logo = true,
        allow_session_lock_restore = true, -- if hyprlock dies, a relaunched hyprlock can take over instead of a stuck black screen
        key_press_enables_dpms = true,  -- wake the screen on input even if hypridle dies
        mouse_move_enables_dpms = true,
    },
    animations = {
        enabled = true,
    },
})

-- Window border colors and width are generated from the active theme by
-- design/apply.py (design/hyprland.lua, loaded after the modules by hypr/floral.lua).
