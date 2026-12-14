#!/usr/bin/env python3
"""Native calendar column coordinated with SwayNC's live notification dropdown."""
from datetime import date
import calendar as month_calendar
import ctypes
import gc
import json
from pathlib import Path
import subprocess
import sys

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell
from quick_panel import QuickSettings
from dropdown_layout import WIDTH, HEIGHT, PANE_WIDTH, INSET, TOP_GAP, calendar_right_margin, bar_anchor

ROOT = Path(__file__).resolve().parent


class CalendarPane(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='local.darkfloral.CalendarPane',
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        for option in ('quick-settings', 'close-quick-settings'):
            self.add_main_option(option, 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE, option, None)
        self.quick = QuickSettings(self)
        self.started = False
        self.release_source = 0
        self.connect('command-line', self.on_command_line)
        self.window = None
        self.opened = False
        self.connect('activate', self.activate_pane)
        self.proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES,
            None, 'org.erikreider.swaync.cc', '/org/erikreider/swaync/cc',
            'org.erikreider.swaync.cc', None)
        self.proxy.connect('g-signal', self.notification_signal)
        self.proxy.connect('notify::g-name-owner', self.owner_changed)

    def service_call(self, name, value=None):
        args = None if value is None else GLib.Variant('(b)', (value,))
        return self.proxy.call_sync(name, args, Gio.DBusCallFlags.NONE, 4000, None).unpack()

    def ensure_started(self):
        if not self.started:
            # Keep listening while both lazily created windows are closed.
            self.hold()
            self.started = True
            self.sync(self.service_call('GetVisibility')[0])

    def on_command_line(self, app, args):
        self.ensure_started()
        options = args.get_options_dict()
        if options.contains('close-quick-settings'):
            self.quick.close()
        elif options.contains('quick-settings'):
            self.quick.on_activate()
        else:
            self.activate_pane()
        return 0

    def activate_pane(self, *_):
        self.ensure_started()
        self.sync(self.service_call('GetVisibility')[0])

    def cancel_release(self):
        if self.release_source:
            GLib.source_remove(self.release_source)
            self.release_source = 0

    def schedule_release(self):
        self.cancel_release()
        # Let compositor exit animations finish before releasing hidden surfaces.
        self.release_source = GLib.timeout_add_seconds(2, self.release_idle_memory)

    def release_idle_memory(self):
        self.release_source = 0
        for window in (self.window, self.quick.window, self.quick.backdrop):
            if window is not None and not window.get_visible():
                window.unrealize()
        gc.collect()
        # Return freed allocator pages on this glibc desktop; optional elsewhere.
        try:
            trim = ctypes.CDLL(None).malloc_trim
            trim.argtypes = [ctypes.c_size_t]
            trim.restype = ctypes.c_int
            trim(0)
        except (AttributeError, OSError):
            pass
        return GLib.SOURCE_REMOVE

    def owner_changed(self, *_):
        if not self.proxy.get_name_owner():
            self.sync(False)

    def notification_signal(self, proxy, sender, signal, parameters):
        if signal == 'SubscribeV2':
            self.sync(parameters.unpack()[2])

    def build(self):
        self.css = Gtk.CssProvider()
        self.css.load_from_path(str(ROOT.parent/'design/calendar.css'))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_name('floral-calendar-window')
        self.window.set_decorated(False)
        self.window.set_app_paintable(True)
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        GtkLayerShell.init_for_window(self.window)
        GtkLayerShell.set_namespace(self.window, 'dark-floral-calendar-pane')
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
        # Match SwayNC's full-height surface and reserved bar area for equal motion.
        GtkLayerShell.set_exclusive_zone(self.window, 0)
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self.window, edge, True)
        GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.ON_DEMAND)
        self.window.connect('key-press-event', self.key_press)
        self.window.connect('delete-event', lambda *_: (self.dismiss(), True)[1])
        self.window.connect('realize', lambda *_: self.update_input_region())
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.window.add(outer)
        self.column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.column.get_style_context().add_class('calendar-column')
        self.column.set_size_request(PANE_WIDTH, HEIGHT - 2 * INSET)
        if bar_anchor()['vertical'] == 'bottom':  # beside the history, which sits above a bottom bar
            self.column.set_margin_bottom(TOP_GAP + INSET)
            outer.pack_end(self.column, False, False, 0)
        else:
            self.column.set_margin_top(TOP_GAP + INSET)
            outer.pack_start(self.column, False, False, 0)
        self.column.connect('size-allocate', lambda *_: self.update_input_region())
        # The chosen day on a tile, like the tiles in quick settings.
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hero.get_style_context().add_class('calendar-hero')
        self.weekday = Gtk.Label(xalign=0)
        self.weekday.get_style_context().add_class('calendar-weekday')
        hero.pack_start(self.weekday, False, False, 0)
        self.date_label = Gtk.Label(xalign=0)
        self.date_label.get_style_context().add_class('calendar-date')
        hero.pack_start(self.date_label, False, False, 0)
        self.column.pack_start(hero, False, False, 0)
        month_row = Gtk.Box(spacing=6)
        month_row.get_style_context().add_class('calendar-month-row')
        previous = Gtk.Button.new_from_icon_name('pan-start-symbolic', Gtk.IconSize.MENU)
        previous.get_style_context().add_class('calendar-nav')
        previous.set_tooltip_text('Previous month')
        previous.get_accessible().set_name('Previous month')
        previous.connect('clicked', lambda *_: self.move_month(-1))
        month_row.pack_start(previous, False, False, 0)
        self.month_label = Gtk.Label(xalign=0.5)
        self.month_label.get_style_context().add_class('calendar-month')
        month_row.pack_start(self.month_label, True, True, 0)
        following = Gtk.Button.new_from_icon_name('pan-end-symbolic', Gtk.IconSize.MENU)
        following.get_style_context().add_class('calendar-nav')
        following.set_tooltip_text('Next month')
        following.get_accessible().set_name('Next month')
        following.connect('clicked', lambda *_: self.move_month(1))
        month_row.pack_end(following, False, False, 0)
        self.column.pack_start(month_row, False, False, 4)
        self.calendar = Gtk.Calendar()
        self.calendar.set_display_options(Gtk.CalendarDisplayOptions.SHOW_DAY_NAMES)
        self.calendar.connect('day-selected', self.selected_day)
        self.calendar.connect('month-changed', self.mark_today)
        self.column.pack_start(self.calendar, False, False, 4)
        today = Gtk.Button(label='Today')
        today.get_style_context().add_class('calendar-today')
        today.set_halign(Gtk.Align.START)
        today.connect('clicked', lambda *_: self.select_today())
        self.column.pack_start(today, False, False, 0)

    def place(self):
        display = Gdk.Display.get_default()
        monitor = display.get_monitor(0)
        try:
            result = subprocess.run(['hyprctl', 'monitors', '-j'], capture_output=True,
                                    text=True, check=True, timeout=2)
            focused = next(m for m in json.loads(result.stdout) if m['focused'])
            for index in range(display.get_n_monitors()):
                candidate = display.get_monitor(index)
                geometry = candidate.get_geometry()
                if (geometry.x, geometry.y) == (focused['x'], focused['y']):
                    monitor = candidate
                    break
        except (OSError, ValueError, StopIteration, subprocess.SubprocessError):
            pass
        GtkLayerShell.set_monitor(self.window, monitor)
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.RIGHT,
                                 calendar_right_margin(monitor.get_geometry().width))

    def sync(self, visible):
        if not self.window:
            if not visible:
                return
            self.build()
        if visible and not self.opened:
            self.cancel_release()
            self.css.load_from_path(str(ROOT.parent/'design/calendar.css'))
            self.place()
            self.select_today()
            self.opened = True
            self.window.show_all()
            self.window.set_focus(self.calendar)
            self.update_input_region()
        elif not visible and self.opened:
            self.opened = False
            self.window.hide()
            self.schedule_release()

    def select_today(self):
        today = date.today()
        self.calendar.select_month(today.month - 1, today.year)
        self.calendar.select_day(today.day)
        self.mark_today()
        self.selected_day()

    def selected_day(self, *_):
        year, month, day = self.calendar.get_date()
        if not day:
            return
        selected = date(year, month + 1, day)
        self.weekday.set_text(selected.strftime('%A'))
        self.date_label.set_text(selected.strftime('%B %-d, %Y'))

    def mark_today(self, *_):
        self.calendar.clear_marks()
        year, month, _ = self.calendar.get_date()
        self.month_label.set_text(date(year, month + 1, 1).strftime('%B %Y'))
        today = date.today()
        if (year, month + 1) == (today.year, today.month):
            self.calendar.mark_day(today.day)

    def move_month(self, delta):
        year, month, day = self.calendar.get_date()
        new_year, new_month = divmod(year * 12 + month + delta, 12)
        if not 1 <= new_year <= 9999:
            return
        day = min(day or 1, month_calendar.monthrange(new_year, new_month + 1)[1])
        self.calendar.select_month(new_month, new_year)
        self.calendar.select_day(day)

    def update_input_region(self):
        if not self.window.get_window():
            return
        position = self.column.translate_coordinates(self.window, 0, 0)
        if position is None:
            return
        x, y = position
        allocation = self.column.get_allocation()
        region = cairo.Region(cairo.RectangleInt(x, y, allocation.width, allocation.height))
        self.window.get_window().input_shape_combine_region(region, 0, 0)

    def dismiss(self):
        self.service_call('SetVisibility', False)
        self.sync(False)

    def key_press(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.dismiss()
            return True
        return False


if __name__ == '__main__':
    raise SystemExit(CalendarPane().run(sys.argv))
