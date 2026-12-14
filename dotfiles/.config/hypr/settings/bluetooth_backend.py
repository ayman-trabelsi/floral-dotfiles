"""BlueZ access on the system bus. Discovery belongs only to this client."""
import re
import threading
from gi.repository import Gio, GLib

ADAPTER='org.bluez.Adapter1'
DEVICE='org.bluez.Device1'
PROPERTIES='org.freedesktop.DBus.Properties'
AGENT_PATH='/local/darkfloral/agent'


def normalize_objects(objects,selected=None):
    adapters=[dict(path=p,name=v[ADAPTER].get('Alias','Bluetooth adapter'),
        powered=v[ADAPTER].get('Powered',False),visible=v[ADAPTER].get('Discoverable',False))
        for p,v in objects.items() if ADAPTER in v]
    adapters.sort(key=lambda a:a['path'])
    adapter=next((a for a in adapters if a['path']==selected),adapters[0] if adapters else None)
    devices=[]
    for path,interfaces in objects.items():
        d=interfaces.get(DEVICE)
        if not d or not adapter or d.get('Adapter')!=adapter['path']:continue
        devices.append(dict(path=path,name=d.get('Alias') or d.get('Name') or d.get('Address','Unknown device'),
            address=d.get('Address',''),paired=d.get('Paired',False),connected=d.get('Connected',False),
            trusted=d.get('Trusted',False),blocked=d.get('Blocked',False),icon=d.get('Icon','bluetooth'),
            battery=interfaces.get('org.bluez.Battery1',{}).get('Percentage')))
    devices.sort(key=lambda d:(not (d['paired'] or d['trusted']),not d['connected'],d['name'].casefold(),d['path']))
    return dict(adapters=adapters,adapter=adapter,devices=devices)


def validate_pin(text,numeric):
    if numeric:
        if not re.fullmatch(r'[0-9]{1,6}',text):raise ValueError('Enter up to six digits.')
        return int(text)
    if not 1<=len(text)<=16:raise ValueError('Enter a PIN of 1–16 characters.')
    return text


class BluetoothClient:
    def __init__(self):
        self._bus=None
        self.scanning=set()
        self.lock=threading.RLock()

    @property
    def bus(self):
        with self.lock:
            if self._bus is None:self._bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
            return self._bus

    def call(self,path,interface,method,parameters=None,timeout=12000):
        result=self.bus.call_sync('org.bluez',path,interface,method,parameters,None,Gio.DBusCallFlags.NONE,timeout,None)
        return result.unpack() if result else None

    def snapshot(self,selected=None):
        objects=self.call('/','org.freedesktop.DBus.ObjectManager','GetManagedObjects')[0]
        return normalize_objects(objects,selected)

    def property(self,path,interface,key,value):
        if interface==ADAPTER:
            valid=bool(re.fullmatch(r'/org/bluez/hci[0-9]+',path)) and key in ('Powered','Discoverable','DiscoverableTimeout')
        else:
            valid=interface==DEVICE and self.valid_device(path) and key in ('Trusted','Blocked')
        if not valid:raise ValueError('Unsupported Bluetooth property.')
        if interface==ADAPTER and key=='Powered' and value is False:
            self.stop_scan(path)
        kind='b' if type(value) is bool else 'u'
        self.call(path,PROPERTIES,'Set',GLib.Variant('(ssv)',(interface,key,GLib.Variant(kind,value))))

    @staticmethod
    def valid_device(path):
        return bool(re.fullmatch(r'/org/bluez/hci[0-9]+/dev_(?:[A-Fa-f0-9]{2}_){5}[A-Fa-f0-9]{2}',path))

    def device(self,path,method):
        if not self.valid_device(path) or method not in ('Pair','Connect','Disconnect','CancelPairing'):
            raise ValueError('Unsupported Bluetooth device action.')
        return self.call(path,DEVICE,method,timeout=90000 if method=='Pair' else 25000)

    def remove(self,adapter,path):
        if not self.valid_device(path) or path.rsplit('/',1)[0]!=adapter:raise ValueError('Invalid device for this adapter.')
        return self.call(adapter,ADAPTER,'RemoveDevice',GLib.Variant('(o)',(path,)))

    def start_scan(self,adapter):
        if not re.fullmatch(r'/org/bluez/hci[0-9]+',adapter):raise ValueError('Invalid Bluetooth adapter.')
        with self.lock:
            if adapter in self.scanning:return
            self.call(adapter,ADAPTER,'StartDiscovery')
            self.scanning.add(adapter)

    def stop_scan(self,adapter):
        with self.lock:
            if adapter not in self.scanning:return
            try:self.call(adapter,ADAPTER,'StopDiscovery')
            finally:self.scanning.discard(adapter)

    def close(self):
        for adapter in tuple(self.scanning):
            try:self.stop_scan(adapter)
            except GLib.Error:pass


AGENT_XML='''<node><interface name="org.bluez.Agent1">
<method name="Release"/>
<method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
<method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/></method>
<method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
<method name="RequestAuthorization"><arg type="o" direction="in"/></method>
<method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="Cancel"/>
</interface></node>'''


class PairingAgent:
    """Export on GTK's main context; pairing D-Bus calls run in worker threads."""
    def __init__(self,client,handler):
        self.client=client;self.handler=handler;self.registered=False
        info=Gio.DBusNodeInfo.new_for_xml(AGENT_XML).interfaces[0]
        self.export=client.bus.register_object(AGENT_PATH,info,self.dispatch,None,None)

    def register(self):
        if not self.registered:
            self.client.call('/org/bluez','org.bluez.AgentManager1','RegisterAgent',GLib.Variant('(os)',(AGENT_PATH,'KeyboardDisplay')))
            self.registered=True
        # Deliberately leave the system's default agent in place. BlueZ uses this
        # application agent for pairings initiated through this connection.

    def dispatch(self,connection,sender,path,interface,method,parameters,invocation):
        # Only the BlueZ service may request pairing UI.
        try:
            owner=self.client.bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','GetNameOwner',GLib.Variant('(s)',('org.bluez',)),None,Gio.DBusCallFlags.NONE,3000,None).unpack()[0]
            if sender!=owner:
                invocation.return_dbus_error('org.bluez.Error.Rejected','Unrecognized pairing service.');return
            if method=='Release':self.registered=False
            self.handler(method,parameters.unpack(),invocation)
        except Exception:
            invocation.return_dbus_error('org.bluez.Error.Rejected','Pairing request could not be handled.')

    def close(self):
        if self.registered:
            try:self.client.call('/org/bluez','org.bluez.AgentManager1','UnregisterAgent',GLib.Variant('(o)',(AGENT_PATH,)))
            except GLib.Error:pass
            self.registered=False
        if self.export:
            self.client.bus.unregister_object(self.export);self.export=0
