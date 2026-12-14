#!/usr/bin/env python3
"""Native Floral settings. No local web server or extra dependencies."""
import json
import os
from pathlib import Path
import re
import shutil
import sys
import subprocess
import threading
import time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, Gio, GLib, Pango
from backend import ROOT, OPTIONS, run, options, networks, apply_desktop
from catalog import GROUPS, PAGES, GROUP_OF, BUILDERS, ROW_ICONS, PAGE_ICONS, resolve
from native import monitors, current_appearance
from pages import NativePages
from bluetooth_page import BluetoothPage
from navigation import SettingsNavigation
from security import snapshot as security_snapshot
from security_page import SecurityPage
from keys_page import KeysPage
from home_page import HomePage, read_home
import keys
from system_pages import (SystemPages, CONFIG, DESIGN, THEMES, current_theme,
                          read_keyboard, read_power, read_notifications, read_apps, read_about,
                          read_region, read_bar, read_widgets)
import motion  # noqa: E402  (desktop/, on the path once system_pages is imported)

HOME = Path.home()
QUICK = str(HOME/'.config/swaync/quick.sh')

class Settings(SettingsNavigation, HomePage, BluetoothPage, NativePages, SecurityPage, KeysPage, SystemPages, Gtk.Application):
    def __init__(self):
        super().__init__(application_id='local.darkfloral.Settings', flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.connect('activate', self.on_activate)
        self.add_main_option('page',0,GLib.OptionFlags.NONE,GLib.OptionArg.STRING,'Open a settings page','PAGE')
        self.connect('command-line',self.on_command_line)
        self.init_bluetooth()
        self.window = None
        self.generation = 0
        self.pending = {}
        self._section = None
        self._hero_text = None
        self.page = None
        self.theme_busy = False

    def on_command_line(self,app,command_line):
        page=command_line.get_options_dict().lookup_value('page',None)
        self.activate()
        if page:
            name=resolve(page.unpack())
            if name is None:return 2
            self.select(name)
        return 0

    def on_activate(self, app):
        if self.window:
            self.window.present()
            return
        Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme', True)
        self.watch_theme()
        self.window=Gtk.ApplicationWindow(application=self, title='Settings')
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        self.window.set_name('dark-floral-settings')
        self.window.set_wmclass('dark-floral-settings','dark-floral-settings')
        self.window.set_default_size(1060,760)
        self.window.set_size_request(780,600)
        self.window.connect('destroy',lambda *_: setattr(self,'window',None))
        self.window.connect('key-press-event', self.on_key)
        # Split header: the sidebar's half holds the title and search, the page's half
        # holds the breadcrumb, refresh and window buttons. Both halves drag the window.
        titlebar=Gtk.Box();titlebar.get_style_context().add_class('settings-titlebar')
        side_header=Gtk.HeaderBar();side_header.set_decoration_layout('');side_header.set_show_close_button(True)
        side_header.get_style_context().add_class('sidebar-header')
        side_header.set_custom_title(Gtk.Box())
        brand=Gtk.Box(spacing=8);mark=Gtk.Box();mark.set_valign(Gtk.Align.CENTER);mark.get_style_context().add_class('brand-mark')
        image=Gtk.Image.new_from_icon_name('emblem-system-symbolic',Gtk.IconSize.MENU);image.set_pixel_size(14);mark.pack_start(image,True,True,0)
        title=Gtk.Label(label='Settings');title.get_style_context().add_class('brand-title')
        brand.pack_start(mark,False,False,0);brand.pack_start(title,False,False,0);side_header.pack_start(brand)
        header=Gtk.HeaderBar(show_close_button=True)
        header.set_decoration_layout(':minimize,maximize,close')
        header.get_style_context().add_class('settings-header')
        header.set_custom_title(Gtk.Box())
        crumbs=Gtk.Box(spacing=6)
        self.crumb_group=Gtk.Label();self.crumb_group.get_style_context().add_class('crumb-group')
        self.crumb_page=Gtk.Label();self.crumb_page.get_style_context().add_class('crumb-page')
        self.crumb_separator=Gtk.Label(label='›');self.crumb_separator.get_style_context().add_class('crumb-group')
        for widget in (self.crumb_group,self.crumb_separator,self.crumb_page):crumbs.pack_start(widget,False,False,0)
        header.pack_start(crumbs)
        refresh=Gtk.Button.new_from_icon_name('view-refresh-symbolic',Gtk.IconSize.MENU)
        refresh.get_style_context().add_class('refresh-control')
        refresh.get_image().set_pixel_size(14)
        refresh.get_accessible().set_name('Refresh current settings')
        refresh.set_tooltip_text('Refresh current settings (F5)');refresh.connect('clicked',lambda *_:self.select(self.page))
        header.pack_end(refresh)
        titlebar.pack_start(side_header,False,False,0);titlebar.pack_start(header,True,True,0)
        self.window.set_titlebar(titlebar)
        root=Gtk.Box();self.window.add(root)
        side=Gtk.Box(orientation=Gtk.Orientation.VERTICAL);side.set_size_request(236,-1);side.set_hexpand(False);side.get_style_context().add_class('sidebar');root.pack_start(side,False,False,0)
        widths=Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL);widths.add_widget(side);widths.add_widget(side_header)
        right=Gtk.Box(orientation=Gtk.Orientation.VERTICAL);right.get_style_context().add_class('settings-content');root.pack_start(right,True,True,0)
        self.build_search(side,right)
        self.nav={}
        for group,pages in GROUPS:
            if group:
                heading=Gtk.Label(label=group,xalign=0);heading.get_style_context().add_class('nav-group');side.pack_start(heading,False,False,0)
            for name,icon,_ in pages:
                b=Gtk.Button();b.get_style_context().add_class('nav-item')
                box=Gtk.Box(spacing=10);box.set_halign(Gtk.Align.START)
                tile=Gtk.Box();tile.get_style_context().add_class('nav-icon')
                image=Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.MENU);image.set_pixel_size(14)
                tile.pack_start(image,True,True,0);box.pack_start(tile,False,False,0)
                box.pack_start(Gtk.Label(label=name,xalign=0),False,False,0);b.add(box)
                b.get_accessible().set_name(name);b.set_tooltip_text(name)
                b.connect('key-press-event',self.nav_key);b.connect('clicked',lambda _,n=name:self.select(n))
                side.pack_start(b,False,False,0);self.nav[name]=b
        art=Gtk.Box();art.get_style_context().add_class('sidebar-art');side.pack_start(art,True,True,0)
        footer=Gtk.Box(spacing=8);footer.get_style_context().add_class('sidebar-footer')
        dot=Gtk.Box();dot.set_valign(Gtk.Align.CENTER);dot.get_style_context().add_class('theme-dot')
        self.theme_label=Gtk.Label(xalign=0);self.theme_label.set_ellipsize(Pango.EllipsizeMode.END);self.theme_label.get_style_context().add_class('muted')
        footer.pack_start(dot,False,False,0);footer.pack_start(self.theme_label,True,True,0);side.pack_end(footer,False,False,0)
        self.update_theme_label()
        scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC);self.page_stack.add_named(scroll,'page')
        self.content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL);self.content.get_style_context().add_class('settings-page');scroll.add(self.content)
        # Footer: key hints on the left, the latest result on the right.
        bar=Gtk.Box(spacing=6);bar.get_style_context().add_class('settings-footer')
        for keys,action in (('Ctrl F','search'),('↑↓','pages'),('F5','refresh'),('Esc','close')):
            key=Gtk.Label(label=keys);key.get_style_context().add_class('key-hint')
            what=Gtk.Label(label=action);what.get_style_context().add_class('key-action')
            bar.pack_start(key,False,False,0);bar.pack_start(what,False,False,0)
        self.message=Gtk.Label(xalign=1);self.message.set_ellipsize(Pango.EllipsizeMode.END);self.message.get_style_context().add_class('status-message')
        bar.pack_end(self.message,True,True,0)
        right.pack_end(bar,False,False,0)
        self.window.show_all();self.select(PAGES[0]);self.nav[PAGES[0]].grab_focus()

    def watch_theme(self):
        """Load styles and reload them whenever theme-switch or apply.py regenerates them."""
        self.css=Gtk.CssProvider();self.css.load_from_path(str(ROOT/'style.css'))
        screen=Gdk.Screen.get_default()
        Gtk.StyleContext.add_provider_for_screen(screen,self.css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        # GTK reads ~/.config/gtk-3.0/gtk.css once; a fresher copy above it keeps scoped rules current.
        self.user_css=Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(screen,self.user_css,Gtk.STYLE_PROVIDER_PRIORITY_USER+1)
        self.theme_monitors=[];self.theme_reload=0
        for path in (DESIGN/'settings.css',DESIGN/'gtk.css',THEMES/'.current'):
            try:
                monitor=Gio.File.new_for_path(str(path)).monitor_file(Gio.FileMonitorFlags.NONE,None)
                monitor.connect('changed',self.theme_changed);self.theme_monitors.append(monitor)
            except GLib.Error:pass

    def theme_changed(self,*_):
        if self.theme_reload:GLib.source_remove(self.theme_reload)
        self.theme_reload=GLib.timeout_add(350,self.reload_theme)

    def reload_theme(self):
        self.theme_reload=0
        try:
            self.css.load_from_path(str(ROOT/'style.css'))
            if (DESIGN/'gtk.css').is_file():self.user_css.load_from_path(str(DESIGN/'gtk.css'))
        except GLib.Error as error:
            print('Settings style reload skipped:',error.message)
        if self.window:
            self.update_theme_label()
            if self.page=='Appearance' and not self.theme_busy:self.select('Appearance')
        return False

    def update_theme_label(self):
        current=current_theme()
        self.theme_label.set_text((current['name'] if current else 'Custom palette')+' · follows your theme')

    def work(self, task, done=None, success='Applied'):
        def worker():
            try:
                result=task()
                def finish():
                    if self.window:
                        if success is not None:self.message.set_text(success)
                        if done: done(result)
                    return False
                GLib.idle_add(finish)
            except Exception as error:
                GLib.idle_add(self.error,str(error))
        threading.Thread(target=worker,daemon=True).start()

    def error(self, text):
        if self.window: self.message.set_text('Could not apply: '+text)
        return False

    def launch(self, args):
        if not shutil.which(args[0]): self.error(args[0]+' is not installed');return
        # Start independently so closing Settings does not close the device tool.
        subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        self.message.set_text('Opened '+args[0])

    def label(self, text, cls=None):
        l=Gtk.Label(label=text,xalign=0);l.set_line_wrap(True)
        if cls:l.get_style_context().add_class(cls)
        target=self._section if self._section is not None and cls=='muted' else self.content
        if target is not self.content:l.get_style_context().add_class('section-description')
        elif cls=='muted' and self._hero_text is not None and len(self._hero_text.get_children())==1:
            target=self._hero_text;l.get_style_context().add_class('page-description')
        target.pack_start(l,False,False,0);return l

    def section(self, title):
        # Sections rise in one after another when a page opens (see settings-motion.css).
        self._rise=min(getattr(self,'_rise',0)+1,5)
        self.label(title,'section').get_style_context().add_class(f'rise-{self._rise}')
        card=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.get_style_context().add_class('settings-card')
        card.get_style_context().add_class(f'rise-{self._rise}')
        self.content.pack_start(card,False,False,0)
        self._section=card
        return card

    def page_header(self, page):
        """Icon tile, page title and (filled in by the first muted label) its description."""
        self._rise=0;self._hero_text=None
        if page=='Home':return  # Home's greeting is its title.
        hero=Gtk.Box(spacing=14);hero.get_style_context().add_class('page-hero');hero.get_style_context().add_class('rise-0')
        tile=Gtk.Box();tile.set_valign(Gtk.Align.START);tile.get_style_context().add_class('page-icon')
        image=Gtk.Image.new_from_icon_name(PAGE_ICONS[page],Gtk.IconSize.MENU);image.set_pixel_size(20)
        tile.pack_start(image,True,True,0);hero.pack_start(tile,False,False,0)
        self._hero_text=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2);self._hero_text.set_valign(Gtk.Align.CENTER)
        title=Gtk.Label(label=page,xalign=0);title.get_style_context().add_class('page-title')
        self._hero_text.pack_start(title,False,False,0);hero.pack_start(self._hero_text,True,True,0)
        self.content.pack_start(hero,False,False,0)

    def row(self, title, detail, control, container=None, icon=None):
        box=Gtk.Box(spacing=14);box.get_style_context().add_class('setting-row')
        tile=Gtk.Box();tile.set_valign(Gtk.Align.CENTER);tile.get_style_context().add_class('row-icon')
        icon=icon or ROW_ICONS.get(title)
        if icon and Gtk.IconTheme.get_default().has_icon(icon):
            image=Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.MENU);image.set_pixel_size(16)
            tile.pack_start(image,True,True,0)
        box.pack_start(tile,False,False,0)
        text=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=5);text.set_valign(Gtk.Align.CENTER)
        l=Gtk.Label(label=title,xalign=0);l.set_ellipsize(Pango.EllipsizeMode.END);l.set_max_width_chars(42);l.set_tooltip_text(title);l.get_style_context().add_class('setting-title');text.pack_start(l,False,False,0)
        if detail:
            l=Gtk.Label(label=detail,xalign=0);l.set_line_wrap(True);l.set_max_width_chars(43);l.get_style_context().add_class('muted');text.pack_start(l,False,False,0)
        control.set_valign(Gtk.Align.CENTER)
        control.get_accessible().set_name(title)
        self.row_controls.setdefault(title, control)
        box.pack_start(text,True,True,0);box.pack_end(control,False,False,0)
        target=container if container is not None else (self._section if self._section is not None else self.content)
        target.pack_start(box,False,False,0)

    def button(self,title,detail,label,args,icon=None):
        b=Gtk.Button(label=label);b.connect('clicked',lambda *_:self.launch(args));self.row(title,detail,b,icon=icon)
        return b

    def info(self,title,detail,value,icon=None):
        l=Gtk.Label(label=value,xalign=1);l.set_line_wrap(True);l.set_max_width_chars(34);l.set_selectable(True)
        l.get_style_context().add_class('row-value');self.row(title,detail,l,icon=icon);return l

    def toggle(self,title,detail,value,action):
        s=Gtk.Switch();s.set_valign(Gtk.Align.CENTER);s.set_active(bool(value))
        def changed(widget, _):
            desired=widget.get_active()
            widget.set_sensitive(False)
            def restore():
                widget.handler_block(handler)
                widget.set_active(not desired)
                widget.handler_unblock(handler)
                return False
            def task():
                try: action(desired)
                except Exception:
                    GLib.idle_add(restore)
                    raise
                finally: GLib.idle_add(widget.set_sensitive,True)
            self.work(task)
        handler=s.connect('notify::active',changed)
        self.row(title,detail,s)
        return s

    def slider(self,title,detail,value,low,high,step,action):
        scale=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,low,high,step)
        scale.set_size_request(205,-1);scale.set_digits(0 if step>=1 else 2);scale.set_value(value)
        scale.set_value_pos(Gtk.PositionType.RIGHT)  # the level beside the slider, as in quick settings
        def changed(widget):
            old=self.pending.pop(title,None)
            if old: GLib.source_remove(old)
            val=widget.get_value()
            def commit():
                self.pending.pop(title,None);self.work(lambda:action(int(val) if step>=1 else round(val,2)));return False
            self.pending[title]=GLib.timeout_add(400,commit)
        scale.connect('value-changed',changed);self.row(title,detail,scale)

    def select(self,page):
        page=resolve(page) or PAGES[0]
        self.focus_target = None
        self.row_controls = {}
        self.search.set_text('')
        self.search_changed()
        self.page_stack.set_visible_child_name('page')
        self.page=page;self.generation+=1;generation=self.generation
        self.message.set_text('')
        self.crumb_group.set_text(GROUP_OF[page]);self.crumb_page.set_text(page)
        self.crumb_group.set_visible(bool(GROUP_OF[page]));self.crumb_separator.set_visible(bool(GROUP_OF[page]))
        for name,b in self.nav.items():
            ctx=b.get_style_context();ctx.remove_class('selected')
            if name==page:ctx.add_class('selected')
        for c in self.content.get_children():self.content.remove(c)
        self._section=None
        self.page_header(page);self.label('Reading current settings…','muted');self.content.show_all()
        def read():
            if page=='Home':return read_home(self.bt)
            if page=='Security':return security_snapshot()
            if page=='Wi-Fi & network': return {'wifi':run('nmcli','radio','wifi')=='enabled','networks':networks()}
            if page=='Bluetooth':return self.bt.snapshot(self.bt_selected)
            if page=='Sound':
                output=run('wpctl','get-volume','@DEFAULT_AUDIO_SINK@');mic=run('wpctl','get-volume','@DEFAULT_AUDIO_SOURCE@')
                return {'volume':float(re.search(r'Volume: ([\d.]+)',output)[1])*100,'mute':'MUTED' in output,'micmute':'MUTED' in mic}
            if page=='Displays':return monitors()
            if page=='Appearance':return current_appearance()
            if page=='Windows & workspaces':return options(OPTIONS)
            if page=='Keyboard & mouse':return read_keyboard()
            if page=='Keys':return keys.snapshot(CONFIG)
            if page=='Power & battery':return read_power(QUICK)
            if page=='Notifications':return read_notifications()
            if page=='Language & region':return read_region()
            if page=='Top bar':return read_bar()
            if page=='Desktop widgets':return read_widgets()
            if page=='Apps & startup':return read_apps()
            if page=='About & updates':return read_about()
            return {}
        def render(data):
            if generation!=self.generation:return
            for c in self.content.get_children():self.content.remove(c)
            self._section=None
            self.page_header(page)
            getattr(self,'build_'+BUILDERS[page])(data)
            self.content.show_all()
            GLib.idle_add(self.focus_search_target)
        self.work(read,render,success=None)

    def build_connections(self,d):
        self.label('Wireless networks, saved connections and nearby devices.','muted')
        self.section('Wireless connection')
        self.toggle('Wi-Fi','Enable or disable the wireless radio.',d['wifi'],lambda v:run('nmcli','radio','wifi','on' if v else 'off'))
        self.section('Nearby networks')
        b=Gtk.Button(label='Scan');b.connect('clicked',lambda *_:self.work(lambda:run('nmcli','device','wifi','rescan'),lambda _:self.select('Wi-Fi & network'),success=''))
        self.row('Nearby networks','Refresh to find networks in range.',b)
        for active,ssid,signal,security in d['networks']:
            b=Gtk.Button(label='Connected' if active else 'Connect');b.set_sensitive(not active);b.connect('clicked',lambda _,s=ssid,sec=security:self.connect_wifi(s,sec))
            strength='excellent' if int(signal)>=75 else 'good' if int(signal)>=50 else 'ok' if int(signal)>=25 else 'weak'
            self.row(ssid,f'{signal}% signal · '+(security or 'Open network'),b,icon=f'network-wireless-signal-{strength}-symbolic')
        if not d['networks']:self.label('No networks found. Enable Wi-Fi and scan again.','muted')
        self.section('Devices & saved connections')
        button=Gtk.Button(label='Bluetooth settings')
        button.connect('clicked',lambda *_:self.select('Bluetooth'))
        self.row('Bluetooth devices','Pair and manage devices inside Settings.',button)
        self.button('Saved connections','Advanced Wi-Fi, VPN and Ethernet profiles.','Manage',['nm-connection-editor'])

    def connect_wifi(self,ssid,security):
        if '802.1X' in security:
            self.launch(['nm-connection-editor']);self.message.set_text('Enterprise Wi-Fi requires identity and certificate settings in the connection editor.');return
        password=''
        if security and security!='--':
            dialog=Gtk.Dialog(title='Connect to '+ssid,transient_for=self.window,modal=True)
            dialog.add_buttons('Cancel',Gtk.ResponseType.CANCEL,'Connect',Gtk.ResponseType.OK)
            box=dialog.get_content_area();box.set_border_width(20);box.set_spacing(12)
            box.add(Gtk.Label(label='Wi-Fi password (leave empty to use saved credentials)'))
            entry=Gtk.Entry();entry.set_visibility(False);entry.set_input_purpose(Gtk.InputPurpose.PASSWORD);entry.set_activates_default(True);box.add(entry);dialog.set_default_response(Gtk.ResponseType.OK)
            dialog.show_all();response=dialog.run();password=entry.get_text();entry.set_text('');dialog.destroy()
            if response!=Gtk.ResponseType.OK:return
        def connect():
            try:
                if password:run('nmcli','--ask','device','wifi','connect',ssid,input=password+'\n')
                else:run('nmcli','device','wifi','connect',ssid)
            except Exception:raise RuntimeError('Connection failed. Check the Wi-Fi password or saved connection settings.') from None
        self.message.set_text('Connecting to '+ssid+'…');self.work(connect,lambda _:self.select('Wi-Fi & network'),success='Connected')

    def build_sound(self,d):
        self.label('Volume and microphone controls use your active audio devices.','muted')
        self.section('Audio output')
        self.slider('Output volume','0–100% of the default output.',min(d['volume'],100),0,100,1,lambda v:run('wpctl','set-volume','@DEFAULT_AUDIO_SINK@',f'{v}%'))
        self.toggle('Mute output','Silence the current speakers or headphones.',d['mute'],lambda v:run('wpctl','set-mute','@DEFAULT_AUDIO_SINK@',str(int(v))))
        self.section('Microphone')
        self.toggle('Mute microphone','Stop audio from the default microphone.',d['micmute'],lambda v:run('wpctl','set-mute','@DEFAULT_AUDIO_SOURCE@',str(int(v))))
        self.section('Devices & applications')
        self.button('Devices and app volume','Choose outputs, inputs and volume for each application.','Open mixer',['pavucontrol'])

    def desktop_toggle(self,title,detail,d,key,on=True,off=False):
        if d.get(key) is None:return
        self.toggle(title,detail,d[key]==on if not isinstance(on,bool) else bool(d[key]),lambda v,k=key:apply_desktop({k:on if v else off}))

    def desktop_slider(self,title,detail,d,key,step=1):
        if d.get(key) is None:return
        low,high=OPTIONS[key]
        self.slider(title,detail,min(max(d[key],low),high),low,high,step,lambda v,k=key:apply_desktop({k:v}))

    def build_desktop(self,d):
        self.label('Window effects, tiling and focus. Changes apply immediately and survive reloads and future logins.','muted')
        self.section('Window effects')
        if d.get('animations.enabled') is not None:
            def animate(on):
                apply_desktop({'animations.enabled':on})
                # Panels, the bar and popups follow the same switch (design/apply.py reads it).
                run(sys.executable,str(DESIGN/'apply.py'),'--no-reload')
                run('systemctl','--user','reload-or-restart','waybar.service')
            self.toggle('Animations','Window transitions, workspace movement and the motion in panels and the bar.',
                        d['animations.enabled'],animate)
            moving=motion.load(CONFIG)
            def move(key):
                def changed(value):
                    def task():
                        motion.save(CONFIG,**{key:value})
                        motion.refresh(CONFIG)
                    self.work(task,success=motion.LABELS[key][value])
                return changed
            self.row('Workspace switch','How the screen moves to another workspace.',
                     self.segmented(list(motion.LABELS['workspaces'].items()),moving['workspaces'],move('workspaces')))
            self.row('Opening windows','How a new window appears and a closed one leaves.',
                     self.segmented(list(motion.LABELS['windows'].items()),moving['windows'],move('windows')))
        self.desktop_toggle('Background blur','Blur behind supported translucent surfaces.',d,'decoration.blur.enabled')
        self.desktop_toggle('Window shadows','Soft shadow under floating and tiled windows.',d,'decoration.shadow.enabled')
        self.desktop_slider('Inactive window opacity','1.00 keeps unfocused windows fully opaque.',d,'decoration.inactive_opacity',0.05)
        self.section('Tiling')
        if d.get('general.layout') is not None:
            self.row('Tiling layout','Dwindle splits the focused window; master keeps one large window.',
                     self.segmented([('dwindle','Dwindle'),('master','Master')],d['general.layout'],lambda v:self.work(lambda:apply_desktop({'general.layout':v}))))
        self.desktop_slider('Inner gaps','Space between tiled windows.',d,'general.gaps_in')
        self.desktop_slider('Outer gaps','Space around the tiled layout.',d,'general.gaps_out')
        self.desktop_slider('Border width','Window outline thickness.',d,'general.border_size')
        self.desktop_slider('Corner rounding','Rounded corners on windows.',d,'decoration.rounding')
        self.section('Focus')
        self.desktop_toggle('Focus follows mouse','Focus the window under the pointer as it moves.',d,'input.follow_mouse',1,0)

    def quick(self,name,value):
        env=os.environ.copy();env['SWAYNC_TOGGLE_STATE']=str(value).lower()
        p=subprocess.run([QUICK,name],env=env,text=True,capture_output=True,timeout=10)
        # quick.sh may return 1 after an already-disabled process has disappeared.
        for _ in range(20):
            if (run(QUICK,name,'status')=='true') == value: return
            time.sleep(0.1)
        raise RuntimeError('Could not change '+name)

    def build_power(self,d):
        self.label('Screen, battery and idle behavior for this session.','muted')
        self.section('Display')
        if d.get('brightness') is not None:
            self.slider('Screen brightness','Brightness of the laptop display.',d['brightness'],5,100,1,lambda v:run('brightnessctl','set',f'{v}%'))
        self.toggle('Night light','Warmer screen colors, easier on the eyes at night (Super + Shift + N).',d['night'],lambda v:self.quick('night',v))
        night=str(CONFIG/'hypr/scripts/night_light.sh')
        self.slider('Night light warmth','Lower is warmer. Changes straight away while night light is on.',d.get('night_temp',4500),2500,6000,100,
                    lambda v:run(night,'temperature',str(v)))
        self.toggle('Stay awake','While enabled, prevents idle dimming, locking and sleep, including lid sleep.',d['awake'],lambda v:self.quick('awake',v))
        self.section('Battery')
        if d['battery']:
            self.info('Battery',d['battery']['detail'],d['battery']['level'])
        else:
            self.label('No battery detected. Power settings below still apply on desktop computers.','muted')
        if d.get('saver'):
            script=str(CONFIG/'hypr/scripts/power_mode.sh')
            state='active now' if d['saver'].get('active')=='yes' else 'not active now'
            self.row('Battery saver',f'Turns off blur, shadows and animations to save power ({state}). Auto: only on battery.',
                     self.segmented([('auto','Auto'),('on','On'),('off','Off')],d['saver'].get('mode','auto'),
                                    lambda v:self.work(lambda:run(script,v),success='Battery saver: '+v)))
        if d['profiles']:
            self.row('Power mode','Balance performance against battery life.',
                     self.segmented([(p,p.replace('-',' ').capitalize()) for p in d['profiles']],d['profile'],
                                    lambda v:self.work(lambda:run('powerprofilesctl','set',v),success='Power mode: '+v)))
        self.section('Gaming')
        gaming=str(CONFIG/'hypr/scripts/gaming_mode.sh')
        self.toggle('Gaming mode','No blur, shadows, animations or gaps, no idle lock, and the performance profile. Super+Alt+G.',
                    d.get('gaming',False),lambda v:run(gaming,'on' if v else 'off'))
        self.section('Idle & sleep')
        idle=str(CONFIG/'hypr/scripts/idle_step.sh')
        summary=None
        def choose(source,seconds):
            def done(text):
                if summary is not None and text: summary.set_text(text)
            self.work(lambda:(run(idle,'set',source,str(seconds)),run(idle,'summary'))[1],done=done,success='Idle schedule saved')
        if d['battery']:
            self.row('Lock on battery','Dims halfway there; the screen turns off 30 s after the lock.',
                     self.segmented([(120,'2 min'),(300,'5 min'),(600,'10 min'),(0,'Never')],d.get('idle_battery',300),
                                    lambda v:choose('battery',v)))
        self.row('Lock when plugged in','The screen turns off 30 s after the lock.',
                 self.segmented([(300,'5 min'),(600,'10 min'),(900,'15 min'),(1800,'30 min'),(0,'Never')],d.get('idle_ac',600),
                                lambda v:choose('ac',v)))
        summary=self.info('Idle schedule',"Stay awake above pauses all of it. Takes effect straight away.",d['idle'] or 'Unknown')
        self.section('Session')
        self.button('Session and power','Lock, log out, suspend, restart or shut down.','Open menu',[str(HOME/'.config/hypr/scripts/wlogout.sh')])

if __name__=='__main__':
    GLib.set_prgname('dark-floral-settings')
    GLib.set_application_name('Floral Settings')
    Settings().run(sys.argv)
