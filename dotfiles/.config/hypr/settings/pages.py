"""Display and appearance editors rendered inside the native Settings window."""
from pathlib import Path
import copy
import sys
import time
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, GLib, GdkPixbuf, Pango
from backend import run
from native import (monitor_specs, begin_display_preview, finish_display_preview,
                    set_appearance, avatar, set_avatar, remove_avatar)


class NativePages:
    def combo(self,choices,current,on_change):
        widget=Gtk.ComboBoxText()
        for value,label in choices:widget.append(str(value),label)
        widget.set_active_id(str(current))
        widget.connect('changed',lambda w:on_change(w.get_active_id()))
        widget.set_valign(Gtk.Align.CENTER)
        return widget

    def spin(self,value,low,high,step,on_change):
        widget=Gtk.SpinButton.new_with_range(low,high,step)
        widget.set_digits(2 if step<1 else 0);widget.set_value(value)
        widget.set_width_chars(6);widget.set_valign(Gtk.Align.CENTER)
        widget.connect('value-changed',lambda w:on_change(w.get_value() if step<1 else w.get_value_as_int()))
        return widget

    def build_displays(self,data):
        self.label('Choose your display settings, then preview before saving. Unconfirmed changes revert after 20 seconds.','muted')
        self.display_draft=monitor_specs(data)
        self.display_widgets={}
        for monitor,spec in zip(data,self.display_draft):
            name=spec['output'];self.section(name)
            self.label(monitor.get('description',''),'muted')
            enable=Gtk.Switch();enable.set_active(not spec['disabled']);enable.set_valign(Gtk.Align.CENTER)
            enable.connect('notify::active',lambda w,_,s=spec:s.update(disabled=not w.get_active()))
            self.row('Display enabled','Keep at least one display enabled.',enable)
            modes=[m.removesuffix('Hz') for m in monitor.get('availableModes',[])]
            if not modes:modes=[spec['mode']]
            current=spec['mode']
            for m in modes:
                if m.split('@')[0]==current.split('@')[0] and '@' in m and '@' in current and abs(float(m.split('@')[1])-float(current.split('@')[1]))<.05:
                    current=m;break
            if current not in modes:modes.insert(0,current)
            spec['mode']=current
            resolutions=list(dict.fromkeys(m.split('@')[0] for m in modes))
            resolution=current.split('@')[0]
            def rate_choices(res):
                return [(m,m.split('@')[-1]+' Hz') for m in modes if m.split('@')[0]==res]
            rate=self.combo(rate_choices(resolution),current,lambda v,s=spec:s.update(mode=v))
            # Capture this output's modes/rate control so multi-monitor callbacks stay independent.
            def resolution_changed(value,s=spec,rate=rate,modes=tuple(modes)):
                choices=[m for m in modes if m.split('@')[0]==value]
                oldrate=s['mode'].split('@')[-1]
                selected=next((m for m in choices if m.split('@')[-1]==oldrate),choices[0])
                rate.remove_all()
                for m in choices:rate.append(m,m.split('@')[-1]+' Hz')
                rate.set_active_id(selected);s['mode']=selected
            res=self.combo([(r,r.replace('x',' × ')) for r in resolutions],resolution,resolution_changed)
            self.row('Resolution','Use a mode supported by this display.',res)
            self.row('Refresh rate','Higher rates make movement smoother.',rate)
            self.row('Scale','1.00 = 100%. Some modes require a compatible scale.',self.spin(spec['scale'],.5,3,.25,lambda v,s=spec:s.update(scale=v)))
            rotate=self.combo([(0,'Normal'),(1,'90°'),(2,'180°'),(3,'270°')],spec['transform'],lambda v,s=spec:s.update(transform=int(v)))
            self.row('Rotation','Rotate the displayed image.',rotate)
            x,y=map(int,spec['position'].split('x'))
            position=Gtk.Box(spacing=8)
            xy={}
            def moved(_,s=spec,xy=xy):
                s['position']=f"{xy['x'].get_value_as_int()}x{xy['y'].get_value_as_int()}"
            for axis,value in [('x',x),('y',y)]:
                position.pack_start(Gtk.Label(label=axis.upper()),False,False,0)
                xy[axis]=self.spin(value,-16384,16384,1,moved);position.pack_start(xy[axis],False,False,0)
            self.row('Position','Coordinates in the desktop layout. Negative positions are supported.',position)
            others=[s['output'] for s in self.display_draft if s['output']!=name]
            if others:
                def arrange(choice,s=spec,xy=xy):
                    if not choice:return
                    edge,target=choice.split(':',1);other=next(o for o in self.display_draft if o['output']==target)
                    def dimensions(o):
                        if o['mode']=='preferred':return (1920,1080)
                        w,h=map(int,o['mode'].split('@')[0].split('x'))
                        if o['transform']%2:w,h=h,w
                        return (round(w/o['scale']),round(h/o['scale']))
                    ox,oy=map(int,other['position'].split('x'));ow,oh=dimensions(other);w,h=dimensions(s)
                    px,py={'left':(ox-w,oy),'right':(ox+ow,oy),'above':(ox,oy-h),'below':(ox,oy+oh)}[edge]
                    xy['x'].set_value(px);xy['y'].set_value(py)
                choices=[('', 'Custom position')]+[(edge+':'+o,label+' '+o) for o in others for edge,label in [('left','Left of'),('right','Right of'),('above','Above'),('below','Below')]]
                self.row('Place beside another display','Updates the position coordinates above.',self.combo(choices,'',arrange))
                self.row('Display mode','Extend the desktop or mirror another output.',self.combo([('','Extend desktop')]+[(o,'Mirror '+o) for o in others],spec['mirror'],lambda v,s=spec:s.update(mirror=v)))
            self.display_widgets[name]={'resolution':res,'rate':rate,'scale':None,'position':xy,'enabled':enable}
        button=Gtk.Button(label='Preview display changes');button.get_style_context().add_class('suggested-action')
        button.connect('clicked',lambda *_:self.preview_displays(button))
        self.section('Preview & save')
        self.row('Apply layout','Keep the changes only when the display looks correct.',button)

    def preview_displays(self,button):
        button.set_sensitive(False)
        def begin():
            try:return begin_display_preview(copy.deepcopy(self.display_draft))
            except Exception:
                GLib.idle_add(button.set_sensitive,True)
                raise
        self.work(begin,lambda folder:self.confirm_displays(folder,button),success='Display preview active')

    def confirm_displays(self,folder,button):
        dialog=Gtk.MessageDialog(transient_for=self.window,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.NONE,text='Keep these display settings?')
        dialog.add_button('Revert',Gtk.ResponseType.CANCEL);dialog.add_button('Keep changes',Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        end=time.monotonic()+19
        def tick():
            remaining=max(0,int(end-time.monotonic()))
            dialog.format_secondary_text(f'Previous settings will be restored in {remaining} seconds.')
            if remaining<=0:
                dialog.response(Gtk.ResponseType.CANCEL);return False
            return True
        tick();timer=GLib.timeout_add_seconds(1,tick)
        response=dialog.run()
        source=GLib.MainContext.default().find_source_by_id(timer)
        if source:source.destroy()
        dialog.destroy()
        button.set_sensitive(True)
        def done(status):
            self.select('Displays')
            self.message.set_text('Display settings saved.' if status=='kept' else 'Previous display settings restored.')
        self.work(lambda:finish_display_preview(folder,response==Gtk.ResponseType.OK),done,success='')

    def build_appearance(self,data):
        self.label('Pick a theme and every panel, bar and app restyles together, including this window.','muted')
        self.theme_picker()
        maker=Gtk.Button(label='New theme')
        maker.connect('clicked',lambda *_:self.launch([sys.executable,str(Path(__file__).resolve().parents[1]/'gallery/gallery.py'),'new']))
        self.row('Make your own theme','From a wallpaper: your colors, corners and top bar, saved as a theme.',maker)
        self.appearance_draft={k:data[k] for k in ('gtk_theme','icon_theme','cursor_theme','cursor_size','font','wallpaper','fit')}
        draft=self.appearance_draft
        self.section('Wallpaper')
        preview=Gtk.Image();self._section.pack_start(preview,False,False,12)
        pathlabel=self.label(Path(draft['wallpaper']).name or 'Choose an image','muted')
        pathlabel.set_ellipsize(Pango.EllipsizeMode.MIDDLE);pathlabel.set_line_wrap(False)
        def show_preview():
            try:
                pixbuf=GdkPixbuf.Pixbuf.new_from_file_at_scale(draft['wallpaper'],600,160,True)
                preview.set_from_pixbuf(pixbuf);pathlabel.set_text(Path(draft['wallpaper']).name)
            except Exception:preview.clear();pathlabel.set_text('Image preview unavailable')
        show_preview()
        choose=Gtk.Button(label='Choose image')
        def browse(_):
            dialog=Gtk.FileChooserDialog(title='Choose wallpaper',transient_for=self.window,action=Gtk.FileChooserAction.OPEN)
            dialog.add_buttons('Cancel',Gtk.ResponseType.CANCEL,'Choose',Gtk.ResponseType.OK)
            images=Gtk.FileFilter();images.set_name('Images');images.add_pixbuf_formats();dialog.add_filter(images)
            if Path(draft['wallpaper']).is_file():dialog.set_filename(draft['wallpaper'])
            if dialog.run()==Gtk.ResponseType.OK:
                draft['wallpaper']=dialog.get_filename();show_preview()
            dialog.destroy()
        choose.connect('clicked',browse);self.row('Desktop image','Choose a local image for all displays.',choose)
        self.row('Image fit','Control how the wallpaper fills each display.',self.segmented([('cover','Fill'),('contain','Fit'),('fill','Stretch'),('tile','Tile')],draft['fit'],lambda v:draft.update(fit=v)))
        wall=Gtk.Button(label='Apply wallpaper')
        wall.connect('clicked',lambda *_:self.save_appearance({k:draft[k] for k in ('wallpaper','fit')},wall))
        self.row('Save wallpaper','Apply now and keep your selection after login.',wall)
        self.avatar_section()
        self.section('Text, icons & cursor')
        # GTK_THEME is pinned dark for this desktop, so only offer installed dark bases.
        dark=[t for t in data['themes'] if 'dark' in t.lower()]
        def choices(items,current):return [(s,s) for s in sorted(set(items+[current]))]
        self.row('Application theme','Dark GTK themes. Reopen applications to pick up a new base theme.',self.combo(choices(dark,draft['gtk_theme']),draft['gtk_theme'],lambda v:draft.update(gtk_theme=v)))
        self.row('Icon theme','Icons used by GTK applications and file pickers.',self.combo(choices(data['icons'],draft['icon_theme']),draft['icon_theme'],lambda v:draft.update(icon_theme=v)))
        self.row('Cursor theme','Changes the pointer in Hyprland and GTK applications.',self.combo(choices(data['cursors'],draft['cursor_theme']),draft['cursor_theme'],lambda v:draft.update(cursor_theme=v)))
        self.row('Cursor size','Pointer size in pixels.',self.spin(draft['cursor_size'],16,64,4,lambda v:draft.update(cursor_size=v)))
        font=Gtk.FontButton.new_with_font(draft['font']);font.set_use_font(False);font.set_use_size(False);font.connect('font-set',lambda w:draft.update(font=w.get_font_name()))
        self.row('Application font','Default GTK application font. Settings keeps its compact type size.',font)
        self.row('Text size','Scales text in the bar, menus, apps and terminal. Reopen apps to see it everywhere.',
                 self.segmented([(p,f'{p}%') for p in (90,100,115,130)],self.text_size(),
                                lambda v:self.work(lambda:run('/usr/bin/python',str(Path.home()/'.config/desktop/floral'),'text-size',str(v)),
                                                   success=f'Text size: {v}%')))
        apply=Gtk.Button(label='Apply appearance')
        apply.connect('clicked',lambda *_:self.save_appearance({k:draft[k] for k in ('gtk_theme','icon_theme','cursor_theme','cursor_size','font') if draft[k]!=data[k]},apply))
        self.row('Save appearance','Apply your selections to desktop applications.',apply)
        self.label('The active theme’s palette stays in charge. Some applications manage their own themes.','muted')

    def avatar_section(self):
        self.section('Your picture')
        current=avatar()
        picture=Gtk.Image();self._section.pack_start(picture,False,False,8)
        try:picture.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(current,96,96,True))
        except Exception:picture.set_from_icon_name('avatar-default-symbolic',Gtk.IconSize.DIALOG)
        def done(_):
            self.select('Appearance')
            self.message.set_text('Picture saved. It shows the next time the screen locks.')
        def browse(_):
            dialog=Gtk.FileChooserDialog(title='Choose your picture',transient_for=self.window,action=Gtk.FileChooserAction.OPEN)
            dialog.add_buttons('Cancel',Gtk.ResponseType.CANCEL,'Choose',Gtk.ResponseType.OK)
            images=Gtk.FileFilter();images.set_name('Images');images.add_pixbuf_formats();dialog.add_filter(images)
            pictures=Path.home()/'Pictures'
            if pictures.is_dir():dialog.set_current_folder(str(pictures))
            chosen=dialog.get_filename() if dialog.run()==Gtk.ResponseType.OK else None
            dialog.destroy()
            if chosen:self.work(lambda:set_avatar(chosen),done,success='')
        choose=Gtk.Button(label='Choose picture');choose.connect('clicked',browse)
        self.row('Lock screen picture','Shown above your name on the lock screen. Cropped to a circle.',choose)
        if current:
            remove=Gtk.Button(label='Remove')
            remove.connect('clicked',lambda *_:self.work(remove_avatar,lambda _:self.select('Appearance'),success='Picture removed.'))
            self.row('Remove picture','Go back to the name only.',remove)

    @staticmethod
    def text_size():
        try:
            import json
            scale=json.loads((Path.home()/'.config/dark-floral/design.json').read_text()).get('text_scale',1)
            return min((90,100,115,130),key=lambda p:abs(p-float(scale)*100))
        except (OSError,ValueError,AttributeError):
            return 100

    def save_appearance(self,values,button):
        if not values:self.message.set_text('No appearance changes to apply.');return
        button.set_sensitive(False)
        def apply():
            try:set_appearance(values)
            finally:GLib.idle_add(button.set_sensitive,True)
        def done(_):
            self.select('Appearance')
            self.message.set_text('Appearance saved.')
        self.work(apply,done,success='')
