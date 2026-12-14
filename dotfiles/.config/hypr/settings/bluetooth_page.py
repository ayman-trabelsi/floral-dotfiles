"""Embedded Bluetooth device list and GTK pairing prompts."""
from gi.repository import Gtk, GLib
from bluetooth_backend import BluetoothClient, PairingAgent, ADAPTER, DEVICE, validate_pin


class BluetoothPage:
    def init_bluetooth(self):
        self.bt=BluetoothClient();self.bt_agent=None;self.bt_selected=None
        self.bt_state=None;self.bt_busy=False;self.bt_refreshing=False
        self.bt_prompt=None;self.bt_prompt_kind=None;self.bt_pairing=None
        self.bt_scan_timers={};self.bt_dismissing=False;self.bt_open_popover=None
        self.bt_timer=GLib.timeout_add_seconds(3,self.bt_tick)
        self.connect('shutdown',self.bt_cleanup)

    def bt_cleanup(self,*_):
        for timer in self.bt_scan_timers.values():
            source=GLib.MainContext.default().find_source_by_id(timer)
            if source:source.destroy()
        self.bt_scan_timers.clear()
        if self.bt_prompt:self.bt_prompt.response(Gtk.ResponseType.CANCEL)
        if self.bt_agent:self.bt_agent.close()
        self.bt.close()
        if self.bt_timer:
            source=GLib.MainContext.default().find_source_by_id(self.bt_timer)
            if source:source.destroy()
            self.bt_timer=0

    def build_bluetooth(self,data):
        self.bt_state=data
        self.label('Pair and manage your Bluetooth devices here.','muted')
        adapter=data['adapter']
        if not adapter:
            self.label('No Bluetooth adapter found. Connect an adapter and refresh.','muted');return
        self.section('Adapter & discovery')
        self.bt_selected=adapter['path']
        if len(data['adapters'])>1:
            def selected(path):self.bt_selected=path;self.select('Bluetooth')
            self.row('Bluetooth adapter','Choose which adapter to manage.',self.combo([(a['path'],a['name']) for a in data['adapters']],self.bt_selected,selected))
        self.toggle('Bluetooth','Enable Bluetooth on '+adapter['name']+'.',adapter['powered'],lambda v:self.bt.property(adapter['path'],ADAPTER,'Powered',v))
        def visible(value):
            if value:self.bt.property(adapter['path'],ADAPTER,'DiscoverableTimeout',180)
            self.bt.property(adapter['path'],ADAPTER,'Discoverable',value)
        visibility=self.toggle('Visible to nearby devices','When enabled, this computer is discoverable for 3 minutes.',adapter['visible'],visible)
        visibility.set_sensitive(adapter['powered'])
        self.bt_scan_button=Gtk.Button()
        self.bt_scan_button.connect('clicked',lambda *_:self.bt_scan(adapter['path']))
        self.row('Find devices','Put your headphones or other device into pairing mode. A scan lasts 20 seconds.',self.bt_scan_button)
        self.bt_cancel=Gtk.Button(label='Cancel pairing')
        self.bt_cancel.connect('clicked',lambda *_:self.bt_cancel_pairing())
        self._section.pack_start(self.bt_cancel,False,False,10)
        self.bt_cancel.set_no_show_all(True)
        self.bt_cancel.set_visible(bool(self.bt_pairing))
        self.bt_devices_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4)
        self.section('Devices').pack_start(self.bt_devices_box,False,False,0)
        self.bt_render_devices(data)

    def bt_render_devices(self,data):
        for child in self.bt_devices_box.get_children():self.bt_devices_box.remove(child)
        if not data['devices']:
            label=Gtk.Label(label='No devices found yet. Start a scan to find nearby devices.',xalign=0)
            label.set_line_wrap(True);label.get_style_context().add_class('muted');self.bt_devices_box.pack_start(label,False,False,14)
        previous=None
        for d in data['devices']:
            group='Saved devices' if d['paired'] or d['trusted'] else 'Nearby & remembered devices'
            if group!=previous:
                label=Gtk.Label(label=group,xalign=0);label.get_style_context().add_class('section')
                self.bt_devices_box.pack_start(label,False,False,4);previous=group
            state='Connected' if d['connected'] else ('Paired' if d['paired'] else 'Not paired')
            if d['blocked']:state+=' · Blocked'
            if d['trusted']:state+=' · Trusted'
            if d['battery'] is not None:state+=f" · Battery {d['battery']}%"
            if d['address']:state+='\n'+d['address']
            actions=Gtk.Box(spacing=8);actions.set_valign(Gtk.Align.CENTER)
            if d['connected']:label,method='Disconnect','Disconnect'
            elif d['paired']:label,method='Connect','Connect'
            else:label,method='Pair','Pair'
            primary=Gtk.Button(label=label);primary.set_sensitive(not d['blocked'] and data['adapter']['powered'])
            primary.connect('clicked',lambda _,dev=d,m=method:self.bt_device_action(dev,m))
            actions.pack_start(primary,False,False,0)
            more=Gtk.MenuButton();more.add(Gtk.Image.new_from_icon_name('view-more-symbolic',Gtk.IconSize.MENU));more.set_tooltip_text('Device options for '+d['name'])
            popover=Gtk.Popover.new(more)
            popover.connect('show',lambda p:setattr(self,'bt_open_popover',p))
            popover.connect('hide',lambda p:setattr(self,'bt_open_popover',None) if self.bt_open_popover is p else None)
            options=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12);options.set_border_width(14)
            trusted=Gtk.CheckButton(label='Trust this device');trusted.set_active(d['trusted']);trusted.set_sensitive(d['paired'])
            def trust(w,dev=d,pop=popover):
                value=w.get_active();pop.popdown()
                self.bt_perform(lambda:self.bt.property(dev['path'],DEVICE,'Trusted',value),'Device trust updated.')
            trusted.connect('toggled',trust);options.pack_start(trusted,False,False,0)
            blocked=Gtk.CheckButton(label='Block this device');blocked.set_active(d['blocked'])
            def block(w,dev=d,pop=popover):
                value=w.get_active();pop.popdown()
                self.bt_perform(lambda:self.bt.property(dev['path'],DEVICE,'Blocked',value),'Device block setting updated.')
            blocked.connect('toggled',block);options.pack_start(blocked,False,False,0)
            forget=Gtk.Button(label='Forget device' if d['paired'] else 'Remove device')
            forget.connect('clicked',lambda _,dev=d,pop=popover:self.bt_forget(dev,pop));options.pack_start(forget,False,False,0)
            popover.add(options);options.show_all();more.set_popover(popover);actions.pack_start(more,False,False,0)
            self.row(d['name'],state,actions,container=self.bt_devices_box)
        self.bt_devices_box.set_sensitive(not self.bt_busy)
        scanning=self.bt_selected in self.bt.scanning
        self.bt_scan_button.set_label('Stop scan' if scanning else 'Find devices')
        self.bt_scan_button.set_sensitive(data['adapter']['powered'] and not self.bt_busy)
        self.bt_devices_box.show_all()

    def bt_forget(self,device,popover):
        popover.popdown()
        dialog=Gtk.MessageDialog(transient_for=self.window,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.NONE,text='Forget '+device['name']+'?')
        dialog.format_secondary_text('This removes its saved pairing. You will need to pair it again to reconnect.')
        dialog.add_button('Cancel',Gtk.ResponseType.CANCEL);dialog.add_button('Forget',Gtk.ResponseType.OK)
        response=dialog.run();dialog.destroy()
        if response==Gtk.ResponseType.OK:
            adapter=device['path'].rsplit('/',1)[0]
            self.bt_perform(lambda:self.bt.remove(adapter,device['path']),'Device forgotten.')

    def bt_perform(self,task,message):
        if self.bt_busy:return
        self.bt_busy=True
        if self.page=='Bluetooth':
            self.bt_devices_box.set_sensitive(False);self.bt_scan_button.set_sensitive(False)
        def worker():
            try:task()
            finally:GLib.idle_add(self.bt_finished)
        self.work(worker,success=message)

    def bt_finished(self):
        self.bt_busy=False;self.bt_pairing=None
        if self.bt_prompt:self.bt_prompt.response(Gtk.ResponseType.CANCEL)
        if self.window and self.page=='Bluetooth':
            self.bt_cancel.hide();self.bt_devices_box.set_sensitive(True)
            self.bt_refresh()
        return False

    def bt_device_action(self,device,method):
        if self.bt_busy:return
        if method in ('Pair','Connect'):
            try:
                if not self.bt_agent:self.bt_agent=PairingAgent(self.bt,self.bt_agent_request)
            except Exception as error:self.error(str(error));return
            if method=='Pair':
                self.bt_pairing=device['path'];self.bt_cancel.show()
        def action():
            if method in ('Pair','Connect'):self.bt_agent.register()
            self.bt.device(device['path'],method)
        self.message.set_text(method+' · '+device['name']+'…')
        self.bt_perform(action,{'Pair':'Device paired. You can now connect.','Connect':'Device connected.','Disconnect':'Device disconnected.'}[method])

    def bt_cancel_pairing(self):
        if self.bt_pairing:
            path=self.bt_pairing
            self.work(lambda:self.bt.device(path,'CancelPairing'),success='Pairing cancelled.')

    def bt_scan(self,path):
        if self.bt_busy:return
        if path in self.bt.scanning:
            self.bt_perform(lambda:self.bt.stop_scan(path),'Scan stopped.');return
        def start():self.bt.start_scan(path)
        def auto_stop():
            if path in self.bt.scanning:self.work(lambda:self.bt.stop_scan(path),success=None)
            self.bt_scan_timers.pop(path,None);return False
        self.bt_perform(start,'Looking for nearby devices…')
        previous=self.bt_scan_timers.pop(path,None)
        if previous:
            source=GLib.MainContext.default().find_source_by_id(previous)
            if source:source.destroy()
        self.bt_scan_timers[path]=GLib.timeout_add_seconds(20,auto_stop)

    def bt_refresh(self):
        if self.bt_refreshing or not self.window or self.page!='Bluetooth':return
        self.bt_refreshing=True
        selected=self.bt_selected
        def read():
            try:return self.bt.snapshot(selected)
            finally:GLib.idle_add(lambda:setattr(self,'bt_refreshing',False))
        def update(data):
            if not self.window or self.page!='Bluetooth' or self.bt_busy or selected!=self.bt_selected:return
            if self.bt_open_popover and self.bt_open_popover.get_visible():return
            if not self.bt_state or data['adapter']!=self.bt_state['adapter'] or data['adapters']!=self.bt_state['adapters']:
                self.select('Bluetooth');return
            if data['devices']!=self.bt_state['devices'] or (hasattr(self,'bt_scan_button') and (self.bt_scan_button.get_label()=='Stop scan')!=(selected in self.bt.scanning)):
                self.bt_render_devices(data)
            self.bt_state=data
        self.work(read,update,success=None)

    def bt_tick(self):
        if self.window and getattr(self,'page',None)=='Bluetooth' and not self.bt_busy:self.bt_refresh()
        return True

    def bt_agent_request(self,method,args,invocation):
        if method in ('Cancel','Release'):
            self.bt_dismissing=True
            if self.bt_prompt:self.bt_prompt.response(Gtk.ResponseType.CANCEL)
            self.bt_dismissing=False
            invocation.return_value(None);return
        path=args[0]
        device=next((d['name'] for d in (self.bt_state or {}).get('devices',[]) if d['path']==path),'Bluetooth device')
        if method in ('DisplayPinCode','DisplayPasskey'):
            code=args[1] if method=='DisplayPinCode' else f'{args[1]:06d}'
            detail=f'Enter {code} on {device}, then press Enter on that device.'
            if method=='DisplayPasskey':detail+=f'\nDigits entered: {args[2]}'
            if self.bt_prompt and self.bt_prompt_kind=='display':self.bt_prompt.format_secondary_text(detail)
            else:
                if self.bt_prompt:self.bt_prompt.response(Gtk.ResponseType.CANCEL)
                dialog=Gtk.MessageDialog(transient_for=self.window,modal=True,message_type=Gtk.MessageType.INFO,buttons=Gtk.ButtonsType.CANCEL,text='Enter the pairing code')
                dialog.format_secondary_text(detail);self.bt_prompt=dialog;self.bt_prompt_kind='display'
                def closed(w,_):
                    self.bt_prompt=None;self.bt_prompt_kind=None;w.destroy()
                    if self.bt_pairing and not self.bt_dismissing:self.bt_cancel_pairing()
                dialog.connect('response',closed);dialog.show_all()
            invocation.return_value(None);return
        if self.bt_prompt:self.bt_prompt.response(Gtk.ResponseType.CANCEL)
        title={'RequestConfirmation':'Confirm the pairing code','RequestPinCode':'Enter the device PIN','RequestPasskey':'Enter the pairing code','RequestAuthorization':'Allow pairing?','AuthorizeService':'Allow this device connection?'}.get(method)
        if not title:
            invocation.return_dbus_error('org.bluez.Error.Rejected','Unsupported pairing request.');return
        dialog=Gtk.Dialog(title=title,transient_for=self.window,modal=True)
        dialog.add_buttons('Cancel',Gtk.ResponseType.CANCEL,'Confirm',Gtk.ResponseType.OK)
        box=dialog.get_content_area();box.set_border_width(20);box.set_spacing(12)
        detail=device
        if method=='RequestConfirmation':detail+=f'\n\n{args[1]:06d}\n\nConfirm that both devices show the same code.'
        if method=='AuthorizeService':detail+='\nAllow access to the requested Bluetooth service?'
        label=Gtk.Label(label=detail);label.set_line_wrap(True);label.set_max_width_chars(48);box.add(label)
        entry=None
        if method in ('RequestPinCode','RequestPasskey'):
            entry=Gtk.Entry();entry.set_max_length(6 if method=='RequestPasskey' else 16)
            if method=='RequestPasskey':entry.set_input_purpose(Gtk.InputPurpose.DIGITS)
            entry.set_activates_default(True);box.add(entry)
        error=Gtk.Label(xalign=0);box.add(error)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        self.bt_prompt=dialog;self.bt_prompt_kind='request'
        def respond(w,response):
            value=None
            if response==Gtk.ResponseType.OK and entry:
                try:
                    pin=validate_pin(entry.get_text(),method=='RequestPasskey')
                    value=GLib.Variant('(u)' if method=='RequestPasskey' else '(s)',(pin,))
                except ValueError as invalid:error.set_text(str(invalid));return
            self.bt_prompt=None;self.bt_prompt_kind=None
            if entry:entry.set_text('')
            w.destroy()
            if response==Gtk.ResponseType.OK:invocation.return_value(value)
            else:invocation.return_dbus_error('org.bluez.Error.Canceled','Pairing cancelled.')
        dialog.connect('response',respond);dialog.show_all()
