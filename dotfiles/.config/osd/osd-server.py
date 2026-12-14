#!/usr/bin/env python3
"""
OSD Server — Cohesive On-Screen Display daemon for Hyprland.

Renders a themed capsule at the bottom centre via GTK3 + gtk-layer-shell for
volume, brightness, and mic mute indicators. Listens on a Unix socket
for commands from the companion osd-ctl script.

Dependencies (all pre-installed):
  - python-gobject (PyGObject)
  - gtk-layer-shell
  - gtk3
"""

import signal
# SIGUSR1 (reload colors) would kill the process while it is still starting up; ignore it
# until the GLib handler below takes over.
signal.signal(signal.SIGUSR1, signal.SIG_IGN)

import gi  # noqa: E402
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")

from gi.repository import Gtk, Gdk, GLib, GtkLayerShell
try:
    from gi.repository import GLibUnix
    _has_glibunix = True
except ImportError:
    _has_glibunix = False
import json
import os
import socket
import struct
import sys
import threading

# ─── Constants ────────────────────────────────────────────────────────────────

SOCKET_PATH = f"/tmp/osd-{os.environ.get('USER', 'user')}.sock"
CSS_PATH = os.path.expanduser("~/.config/osd/osd.css")
EDGE_MARGIN = 72  # px above the bottom screen edge, clear of the dock's hover strip
WIDTH = 340
SLIDE_MS = 160  # the bar glides to its new value
THEMES_DIR = os.path.expanduser("~/.config/themes")
CURRENT_THEME_FILE = os.path.join(THEMES_DIR, ".current")
HIDE_DELAY_MS = 1500
FADE_OUT_MS = 0  # Hyprland's layer animation slides the popup out

# Icons come from the desktop's shared map (desktop/icons.py) so the OSD, the bar and
# quick settings show the same glyph for the same state.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "desktop"))
import icons  # noqa: E402

VOLUME_ICONS = icons.VOLUME
BRIGHTNESS_ICONS = icons.BRIGHTNESS
NIGHT_ICONS = icons.NIGHT
NIGHT_RANGE = (2500, 6500)  # kelvin: the bar fills as the screen gets warmer
MIC_ICONS = icons.MIC


class OSDWindow:
    """GTK3 Layer Shell window for the OSD overlay."""

    def __init__(self):
        self._hide_timer_id = None
        self._visible = False
        self._fraction = 0.0
        self._slide = None

        # ── Build GTK window ─────────────────────────────────────────────
        self.window = Gtk.Window()
        self.window.set_name("osd-window")
        self.window.set_decorated(False)
        self.window.set_app_paintable(True)

        # Enable true RGBA transparency for the window
        screen = self.window.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.window.set_visual(visual)

        # ── Layer Shell setup ────────────────────────────────────────────
        GtkLayerShell.init_for_window(self.window)
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(self.window, "osd-overlay")
        # Bottom centre: anchoring only BOTTOM keeps it in the middle horizontally.
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.TOP, False)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.LEFT, False)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.RIGHT, False)
        GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.BOTTOM, EDGE_MARGIN)
        # Never push windows or move screen (0 exclusive zone)
        GtkLayerShell.set_exclusive_zone(self.window, 0)
        GtkLayerShell.set_keyboard_mode(
            self.window, GtkLayerShell.KeyboardMode.NONE
        )

        # ── Layout ───────────────────────────────────────────────────────
        # A capsule: icon tile | name and value above a slim slider.
        self.box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.box.set_name("osd-box")
        self.box.set_size_request(WIDTH, -1)

        tile = Gtk.Box()
        tile.set_name("osd-tile")
        tile.set_valign(Gtk.Align.CENTER)
        self.icon_label = Gtk.Label()
        self.icon_label.set_name("osd-icon")
        self.icon_label.set_halign(Gtk.Align.CENTER)
        tile.pack_start(self.icon_label, True, True, 0)
        self.box.pack_start(tile, False, False, 0)

        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        column.set_valign(Gtk.Align.CENTER)
        header = Gtk.Box(spacing=8)
        self.title_label = Gtk.Label(xalign=0)
        self.title_label.set_name("osd-title")
        self.title_label.set_ellipsize(3)  # Pango.EllipsizeMode.END
        self.value_label = Gtk.Label(xalign=1)
        self.value_label.set_name("osd-label")
        header.pack_start(self.title_label, True, True, 0)
        header.pack_end(self.value_label, False, False, 0)
        column.pack_start(header, False, False, 0)

        self.progress = Gtk.ProgressBar()
        self.progress.set_name("osd-progress")
        column.pack_start(self.progress, False, False, 0)
        self.box.pack_start(column, True, True, 0)

        self.window.add(self.box)

        # Load CSS
        self._load_theme_css()

        # Connect SIGUSR1 to reload theme
        if _has_glibunix and hasattr(GLibUnix, "signal_add"):
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self._on_sigusr1)
        else:
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self._on_sigusr1)

    def _get_current_theme_dir(self):
        """Return the active theme's directory, or None (built-in palette) if unset/missing."""
        try:
            with open(CURRENT_THEME_FILE, "r") as f:
                slug = f.read().strip()
            theme_dir = os.path.join(THEMES_DIR, slug)
            if os.path.isdir(theme_dir):
                return theme_dir
        except (FileNotFoundError, IOError):
            pass
        return None

    def _parse_colors_conf(self, path):
        """Parse a simple key=value colors.conf file."""
        colors = {}
        try:
            with open(path, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, val = line.split("=", 1)
                        colors[key.strip()] = val.strip()
        except (FileNotFoundError, IOError):
            pass
        return colors

    def _load_theme_css(self):
        """Load OSD CSS and inject theme colors."""
        theme_dir = self._get_current_theme_dir()
        colors = self._parse_colors_conf(os.path.join(theme_dir, "colors.conf")) if theme_dir else {}

        # Built-in palette for keys the theme doesn't define
        defaults = {
            "bg": "#1a1b26",
            "fg": "#c0caf5",
            "surface": "#24283b",
            "overlay": "#414868",
            "muted": "#565f89",
            "accent1": "#7aa2f7",
            "accent2": "#bb9af7",
            "accent3": "#7dcfff",
            "accent4": "#9ece6a",
            "warn": "#e0af68",
            "error": "#f7768e",
        }
        for k, v in defaults.items():
            if k not in colors:
                colors[k] = v

        # Build CSS with color definitions
        color_defs = f"""
@define-color bg_color {colors['bg']};
@define-color fg_color {colors['fg']};
@define-color surface_color {colors['surface']};
@define-color overlay_color {colors['overlay']};
@define-color muted_color {colors['muted']};
@define-color accent1_color {colors['accent1']};
@define-color accent2_color {colors['accent2']};
@define-color accent3_color {colors['accent3']};
@define-color accent4_color {colors['accent4']};
@define-color warn_color {colors['warn']};
@define-color error_color {colors['error']};
"""
        # Read OSD CSS file
        try:
            with open(CSS_PATH, "r") as f:
                osd_css = f.read()
        except (FileNotFoundError, IOError):
            osd_css = ""

        full_css = color_defs + "\n" + osd_css

        # Apply CSS
        screen = Gdk.Screen.get_default()
        provider = Gtk.CssProvider()
        try:
            provider.load_from_data(full_css.encode("utf-8"))
        except GLib.Error as e:
            print(f"[osd-server] CSS error: {e}", file=sys.stderr)
            return

        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self._css_provider = provider

    def _on_sigusr1(self):
        """Reload theme colors on SIGUSR1."""
        print("[osd-server] Reloading theme colors...", file=sys.stderr)
        # Remove old provider
        if hasattr(self, "_css_provider"):
            screen = Gdk.Screen.get_default()
            Gtk.StyleContext.remove_provider_for_screen(screen, self._css_provider)
        self._load_theme_css()
        return True  # Keep signal handler active

    def show_osd(self, osd_type, value, muted=False, label=""):
        """Show the OSD with the given type and value."""
        # Cancel any pending hide timer
        if self._hide_timer_id is not None:
            GLib.source_remove(self._hide_timer_id)
            self._hide_timer_id = None

        level = "high" if value > 66 else "mid" if value > 33 else "low"
        bar = True
        if osd_type == "volume":
            icon = icons.volume(value, muted, label)  # headphones for a headset
            title = label or "Volume"
            text = "Muted" if muted else f"{value}%"
        elif osd_type == "brightness":
            icon = BRIGHTNESS_ICONS[level]
            title = label or "Brightness"
            text = f"{value}%"
        elif osd_type == "mic":
            icon = MIC_ICONS["muted" if muted else "on"]
            title = label or "Microphone"
            text = "Muted" if muted else "On"
            bar = False
        elif osd_type == "night":
            # value is the warmth in kelvin; "muted" means night light is off.
            icon = NIGHT_ICONS["off" if muted else "on"]
            title = "Night light"
            text = "Off" if muted else f"On · {value} K"
            warm, cold = NIGHT_RANGE
            value = 0 if muted else round(max(0, min(1, (cold - value) / (cold - warm))) * 100)
            bar = not muted
            muted = False  # off is not a warning, keep the tile in the accent color
        else:
            return

        changed = self.icon_label.get_text() != icon
        self.icon_label.set_text(icon)
        self.title_label.set_text(title)
        self.value_label.set_text(text)
        ctx = self.box.get_style_context()
        if changed:
            # A new icon (louder, muted, another device) springs in. GTK restarts a CSS
            # animation only when its name changes, so two classes take turns.
            fresh = "morph-b" if ctx.has_class("morph-a") else "morph-a"
            ctx.remove_class("morph-a" if fresh == "morph-b" else "morph-b")
            ctx.add_class(fresh)
        for name in ("volume", "brightness", "mic", "night", "muted"):
            ctx.remove_class(name)
        ctx.add_class(osd_type)
        if muted:
            ctx.add_class("muted")

        # Show window
        if not self._visible:
            self.window.show_all()
            self._visible = True
            self._fraction = min(value / 100.0, 1.0)
            self.progress.set_fraction(self._fraction)
        self.progress.set_visible(bar)
        self._glide(min(value / 100.0, 1.0) if bar else 0.0)

        # Schedule hide
        self._hide_timer_id = GLib.timeout_add(HIDE_DELAY_MS, self._start_fade_out)

    def _glide(self, target):
        """Ease the bar from where it is to target instead of jumping."""
        if self._slide is not None:
            GLib.source_remove(self._slide)
        start, began = self._fraction, GLib.get_monotonic_time()

        def step():
            t = min((GLib.get_monotonic_time() - began) / (SLIDE_MS * 1000), 1.0)
            eased = 1 - (1 - t) ** 3
            self._fraction = start + (target - start) * eased
            self.progress.set_fraction(self._fraction)
            if t >= 1.0:
                self._slide = None
                return False
            return True

        self._slide = GLib.timeout_add(16, step)

    def _start_fade_out(self):
        """Begin fade-out animation, then hide."""
        ctx = self.window.get_style_context()
        ctx.remove_class("fade-in")
        ctx.add_class("fade-out")
        # After fade-out completes, actually hide the window
        GLib.timeout_add(max(FADE_OUT_MS, 1), self._hide_window)
        self._hide_timer_id = None
        return False  # Don't repeat

    def _hide_window(self):
        """Actually hide the window after fade-out."""
        self.window.hide()
        self._visible = False
        ctx = self.window.get_style_context()
        ctx.remove_class("fade-out")
        return False  # Don't repeat


class OSDServer:
    """Unix socket server that receives OSD commands."""

    def __init__(self, osd_window):
        self.osd = osd_window
        self.server_socket = None

    def start(self):
        """Start the Unix socket listener in a background thread."""
        # Clean up stale socket
        if os.path.exists(SOCKET_PATH):
            os.unlink(SOCKET_PATH)

        self.server_socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.server_socket.bind(SOCKET_PATH)
        os.chmod(SOCKET_PATH, 0o600)

        thread = threading.Thread(target=self._listen, daemon=True)
        thread.start()

    def _listen(self):
        """Listen for incoming OSD commands."""
        while True:
            try:
                data, _ = self.server_socket.recvfrom(1024)
                msg = json.loads(data.decode("utf-8"))
                osd_type = msg.get("type", "")
                value = int(msg.get("value", 0))
                muted = bool(msg.get("muted", False))
                label = str(msg.get("label", ""))[:48]
                # Dispatch to GTK main thread
                GLib.idle_add(self.osd.show_osd, osd_type, value, muted, label)
            except json.JSONDecodeError:
                print("[osd-server] Invalid JSON received", file=sys.stderr)
            except Exception as e:
                print(f"[osd-server] Error: {e}", file=sys.stderr)

    def cleanup(self):
        """Clean up socket on exit."""
        if self.server_socket:
            self.server_socket.close()
        if os.path.exists(SOCKET_PATH):
            os.unlink(SOCKET_PATH)


def main():
    # Ensure only one instance runs
    if os.path.exists(SOCKET_PATH):
        try:
            # Test if socket is live
            test_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            test_sock.connect(SOCKET_PATH)
            test_sock.close()
            print("[osd-server] Another instance is already running.", file=sys.stderr)
            sys.exit(0)
        except (ConnectionRefusedError, OSError):
            # Stale socket, clean up
            os.unlink(SOCKET_PATH)

    osd_window = OSDWindow()
    server = OSDServer(osd_window)

    # Clean up on exit
    def on_sigterm(*args):
        server.cleanup()
        Gtk.main_quit()

    signal.signal(signal.SIGTERM, on_sigterm)
    signal.signal(signal.SIGINT, on_sigterm)

    server.start()
    print("[osd-server] Running. Listening on", SOCKET_PATH, file=sys.stderr)

    try:
        Gtk.main()
    finally:
        server.cleanup()


if __name__ == "__main__":
    main()
