#!/usr/bin/env python3
"""Floral Alt+Tab: a strip of window previews, most recently used first.

`switcher.py next|prev` asks the resident switcher (started on first use) to open or
step; releasing Alt switches. `switcher.py --service` runs the switcher itself.
"""
import os
from pathlib import Path
import socket
import subprocess
import sys

HERE = Path(__file__).resolve().parent
COMMANDS = ('next', 'prev')


def socket_path():
    return Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'floral-switcher.sock'


def send(command):
    """Forward to the running switcher without loading GTK, so Alt+Tab stays instant."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(1)
        client.connect(str(socket_path()))
        client.sendall(command.encode() + b'\n')


def main(argv):
    command = argv[1] if len(argv) > 1 else 'next'
    if command == '--service':
        return Service().run(argv[2:3])
    if command not in COMMANDS:
        print(f'usage: {Path(argv[0]).name} [next|prev|--service]', file=sys.stderr)
        return 2
    try:
        send(command)
    except OSError:
        # First use: start the resident switcher; it opens for this key press itself.
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--service', command],
                         start_new_session=True, stdout=subprocess.DEVNULL)
    return 0


if __name__ != '__main__' or (len(sys.argv) > 1 and sys.argv[1] == '--service'):
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk
    try:
        gi.require_version('GtkLayerShell', '0.1')
        from gi.repository import GtkLayerShell
    except (ValueError, ImportError):
        GtkLayerShell = None
    sys.path.insert(0, str(HERE))
    import windows

    CSS = Path.home() / '.config/design/switcher.css'
    PREVIEW_W, PREVIEW_H = 192, 120

    class Card(Gtk.EventBox):
        def __init__(self, service, client):
            super().__init__()
            self.client = client
            self.set_visible_window(False)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            box.get_style_context().add_class('switcher-card')
            self.box = box
            frame = Gtk.Box()
            frame.get_style_context().add_class('switcher-preview')
            frame.set_size_request(PREVIEW_W, PREVIEW_H)
            self.preview = Gtk.Image()
            self.preview.set_hexpand(True)
            self.preview.set_vexpand(True)
            frame.pack_start(self.preview, True, True, 0)
            name, title = windows.label(client)
            self.icon_name = service.icon_for(client)
            self.preview.set_from_icon_name(self.icon_name, Gtk.IconSize.DIALOG)
            self.preview.set_pixel_size(64)
            meta = Gtk.Box(spacing=8)
            icon = Gtk.Image.new_from_icon_name(self.icon_name, Gtk.IconSize.LARGE_TOOLBAR)
            icon.set_pixel_size(24)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            text.set_hexpand(True)
            heading = Gtk.Label(label=name, xalign=0)
            heading.get_style_context().add_class('switcher-name')
            heading.set_ellipsize(3)
            sub = Gtk.Label(label=title, xalign=0)
            sub.get_style_context().add_class('switcher-title')
            sub.set_ellipsize(3)
            sub.set_max_width_chars(18)
            heading.set_max_width_chars(14)
            text.pack_start(heading, False, False, 0)
            text.pack_start(sub, False, False, 0)
            workspace = Gtk.Label(label=str(client.get('workspace', {}).get('name') or ''))
            workspace.get_style_context().add_class('switcher-workspace')
            workspace.set_valign(Gtk.Align.CENTER)
            for child in (icon, text, workspace):
                meta.pack_start(child, child is text, child is text, 0)
            box.pack_start(frame, False, False, 0)
            box.pack_start(meta, False, False, 0)
            self.add(box)
            self.connect('button-press-event', lambda *_: service.pick(self) or True)
            self.load_cached(service)

        def load_cached(self, service):
            path = service.preview_path(self.client)
            if path.is_file():
                self.show_preview(path)

        def show_preview(self, path):
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), PREVIEW_W - 12, PREVIEW_H - 12, True)
            except GLib.Error:
                return
            self.preview.set_from_pixbuf(pixbuf)

    class Service(Gtk.Application):
        def __init__(self):
            super().__init__(application_id='desktop.floral.Switcher',
                             flags=Gio.ApplicationFlags.NON_UNIQUE)
            self.window = None
            self.cards = []
            self.index = 0
            self.scroll_target = None
            self.pending = []

        def run(self, first):
            self.first = first[0] if first else None
            return super().run([sys.argv[0]])

        def do_startup(self):
            Gtk.Application.do_startup(self)
            self.hold()
            self.load_css()
            path = socket_path()
            if path.exists():
                path.unlink()
            self.listener = Gio.SocketService()
            self.listener.add_address(Gio.UnixSocketAddress.new(str(path)), Gio.SocketType.STREAM,
                                      Gio.SocketProtocol.DEFAULT, None)
            self.listener.connect('incoming', self.on_incoming)
            self.listener.start()
            self.build()

        def do_activate(self):
            if self.first:
                self.command(self.first)
                self.first = None

        # --- socket ------------------------------------------------------------
        def on_incoming(self, _service, connection, _source):
            stream = Gio.DataInputStream.new(connection.get_input_stream())
            line, _ = stream.read_line_utf8(None)
            connection.close(None)
            if line in COMMANDS:
                self.command(line)
            return True

        def command(self, name):
            if self.window.get_visible():
                self.move(1 if name == 'next' else -1)
            else:
                self.open(backwards=name == 'prev')

        # --- window -------------------------------------------------------------
        def load_css(self):
            provider = Gtk.CssProvider()
            try:
                provider.load_from_path(str(CSS))
            except GLib.Error as error:
                print(f'Switcher: {CSS} could not be loaded ({error.message}); run: floral theme apply',
                      file=sys.stderr)
                return
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_USER)
            # Follow theme changes without restarting.
            self.css_monitor = Gio.File.new_for_path(str(CSS)).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self.css_monitor.connect('changed', lambda *_: provider.load_from_path(str(CSS)) if CSS.is_file() else None)

        def build(self):
            self.window = window = Gtk.ApplicationWindow(application=self)
            window.set_name('floral-switcher')
            window.set_decorated(False)
            window.set_app_paintable(True)
            visual = window.get_screen().get_rgba_visual()
            if visual:
                window.set_visual(visual)
            if GtkLayerShell and GtkLayerShell.is_supported():
                GtkLayerShell.init_for_window(window)
                GtkLayerShell.set_namespace(window, 'floral-switcher')
                GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
                GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
                GtkLayerShell.set_exclusive_zone(window, -1)
            window.connect('key-press-event', self.on_key)
            window.connect('key-release-event', self.on_release)
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            panel.get_style_context().add_class('switcher-panel')
            self.scroller = Gtk.ScrolledWindow()
            self.scroller.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.NEVER)
            self.strip = Gtk.Box(spacing=12)
            self.strip.get_style_context().add_class('switcher-strip')
            self.scroller.add(self.strip)
            panel.pack_start(self.scroller, True, True, 0)
            self.hint = Gtk.Label()
            self.hint.get_style_context().add_class('switcher-hint')
            self.hint.set_markup('<b>Tab</b> next   <b>Shift</b> back   <b>Q</b> close window   '
                                 '<b>Esc</b> cancel   release <b>Alt</b> to switch')
            panel.pack_start(self.hint, False, False, 0)
            window.add(panel)

        def monitor_width(self):
            display = Gdk.Display.get_default()
            monitor = display.get_monitor_at_window(self.window.get_window()) if self.window.get_window() \
                else display.get_primary_monitor() or display.get_monitor(0)
            return monitor.get_geometry().width if monitor else 1280

        def open(self, backwards=False):
            clients = windows.windows()
            if not clients:
                return
            for child in self.strip.get_children():
                child.destroy()
            self.cards = [Card(self, client) for client in clients]
            for card in self.cards:
                self.strip.pack_start(card, False, False, 0)
            # As wide as the cards need, at most the screen minus a margin; the rest scrolls.
            needed = len(self.cards) * (PREVIEW_W + 28) + 32
            self.scroller.set_size_request(min(needed, self.monitor_width() - 160), -1)
            self.index = windows.start_index(len(self.cards), backwards)
            self.window.show_all()
            self.select(self.index, animate=False)
            self.capture(clients)
            # Alt may already be up (a quick tap): switch straight away. Wayland sends the
            # held modifiers when the switcher gets the keyboard, so the check is reliable there.
            if GtkLayerShell and GtkLayerShell.is_layer_window(self.window):
                GLib.timeout_add(120, self.check_alt)

        def check_alt(self):
            keymap = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
            if self.window.get_visible() and not keymap.get_modifier_state() & Gdk.ModifierType.MOD1_MASK:
                self.commit()
            return False

        def hide(self):
            self.window.hide()
            for process in self.pending:
                process.force_exit()
            self.pending = []

        # --- previews ---------------------------------------------------------------
        def preview_path(self, client):
            return windows.runtime() / f"{client['address'].removeprefix('0x') or 'window'}.png"

        def icon_for(self, client):
            theme = Gtk.IconTheme.get_default()
            for name in (client.get('class') or '', client.get('initialClass') or ''):
                if not name:
                    continue
                info = None
                for desktop in (f'{name}.desktop', f'{name.lower()}.desktop'):
                    try:
                        info = Gio.DesktopAppInfo.new(desktop)
                        break
                    except TypeError:  # no such desktop file
                        continue
                if info and info.get_icon():
                    icon = info.get_icon()
                    if isinstance(icon, Gio.ThemedIcon):
                        return icon.get_names()[0]
                for candidate in (name, name.lower()):
                    if theme.has_icon(candidate):
                        return candidate
            return 'application-x-executable'

        def capture(self, clients):
            visible = windows.visible_workspaces()
            for card in self.cards:
                target = self.preview_path(card.client)
                self.try_capture(card, windows.preview_commands(card.client, visible, target), target)

        def try_capture(self, card, commands, target):
            if not commands:
                return
            try:
                process = Gio.Subprocess.new(commands[0], Gio.SubprocessFlags.STDERR_SILENCE)
            except GLib.Error:
                return self.try_capture(card, commands[1:], target)
            self.pending.append(process)

            def done(proc, result):
                if proc in self.pending:
                    self.pending.remove(proc)
                try:
                    proc.wait_finish(result)
                except GLib.Error:
                    return
                if proc.get_successful() and target.is_file():
                    card.show_preview(target)
                else:
                    self.try_capture(card, commands[1:], target)
            process.wait_async(None, done)

        # --- selection ----------------------------------------------------------------
        def select(self, index, animate=True):
            if not self.cards:
                return
            for card in self.cards:
                card.box.get_style_context().remove_class('selected')
            self.index = index % len(self.cards)
            card = self.cards[self.index]
            card.box.get_style_context().add_class('selected')
            GLib.idle_add(self.scroll_to, card, animate)

        def scroll_to(self, card, animate):
            adjustment = self.scroller.get_hadjustment()
            allocation = card.get_allocation()
            page = adjustment.get_page_size()
            value = adjustment.get_value()
            if allocation.x < value:
                target = allocation.x - 16
            elif allocation.x + allocation.width > value + page:
                target = allocation.x + allocation.width - page + 16
            else:
                return False
            target = max(adjustment.get_lower(), min(target, adjustment.get_upper() - page))
            if not animate:
                adjustment.set_value(target)
                return False
            start, began = value, None

            def tick(widget, clock):
                nonlocal began
                now = clock.get_frame_time()
                began = began or now
                t = min(1.0, (now - began) / 220000)
                eased = 1 - (1 - t) ** 3
                adjustment.set_value(start + (target - start) * eased)
                return t < 1.0
            self.scroller.add_tick_callback(tick)
            return False

        def move(self, delta):
            self.select(windows.step(self.index, len(self.cards), delta))

        def pick(self, card):
            self.select(self.cards.index(card))
            self.commit()

        def commit(self):
            if not self.window.get_visible():
                return
            client = self.cards[self.index].client if self.cards else None
            self.hide()
            if client:
                windows.focus(client)

        def close_selected(self):
            if not self.cards:
                return
            card = self.cards.pop(self.index)
            windows.close(card.client)
            card.destroy()
            if not self.cards:
                self.hide()
                return
            self.select(min(self.index, len(self.cards) - 1))

        # --- keys -----------------------------------------------------------------------
        def on_key(self, _window, event):
            key = Gdk.keyval_name(event.keyval) or ''
            shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
            if key in ('Tab', 'ISO_Left_Tab'):
                self.move(-1 if shift or key == 'ISO_Left_Tab' else 1)
            elif key in ('Right', 'l', 'L', 'Down'):
                self.move(1)
            elif key in ('Left', 'h', 'H', 'Up'):
                self.move(-1)
            elif key in ('Return', 'KP_Enter', 'space'):
                self.commit()
            elif key == 'Escape':
                self.hide()
            elif key in ('q', 'Q'):
                self.close_selected()
            else:
                return False
            return True

        def on_release(self, _window, event):
            if (Gdk.keyval_name(event.keyval) or '') in ('Alt_L', 'Alt_R', 'Meta_L', 'Meta_R'):
                self.commit()
                return True
            return False


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
