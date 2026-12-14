import unittest
from unittest.mock import Mock
from bluetooth_backend import BluetoothClient, PairingAgent, normalize_objects, validate_pin

class BluetoothTests(unittest.TestCase):
    def test_device_states_and_adapter_filter(self):
        objects={'/org/bluez/hci0':{'org.bluez.Adapter1':{'Alias':'Laptop','Powered':True}},
          '/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF':{'org.bluez.Device1':{'Alias':'Headphones','Adapter':'/org/bluez/hci0','Paired':True,'Connected':True,'Trusted':False}},
          '/org/bluez/hci1/dev_11_22_33_44_55_66':{'org.bluez.Device1':{'Alias':'Other adapter','Adapter':'/org/bluez/hci1'}}}
        result=normalize_objects(objects)
        self.assertEqual(len(result['devices']),1)
        self.assertTrue(result['devices'][0]['connected'])
        self.assertFalse(result['devices'][0]['trusted'])
    def test_no_adapter_is_a_supported_state(self):
        self.assertIsNone(normalize_objects({})['adapter'])
    def test_scan_stops_only_our_session(self):
        client=BluetoothClient();client.call=Mock(return_value=None)
        client.stop_scan('/org/bluez/hci0');client.call.assert_not_called()
        client.start_scan('/org/bluez/hci0');client.stop_scan('/org/bluez/hci0')
        self.assertEqual([c.args[2] for c in client.call.call_args_list],['StartDiscovery','StopDiscovery'])
    def test_device_methods_are_allowlisted(self):
        client=BluetoothClient();client.call=Mock()
        with self.assertRaises(ValueError):client.device('/not/bluez','Pair')
        with self.assertRaises(ValueError):client.device('/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF','RemoveEverything')
    def test_pairing_agent_does_not_replace_default_agent(self):
        agent=PairingAgent.__new__(PairingAgent);agent.client=Mock();agent.registered=False
        agent.register();agent.register()
        self.assertEqual(agent.client.call.call_count,1)
        self.assertEqual(agent.client.call.call_args.args[2],'RegisterAgent')
    def test_agent_rejects_non_bluez_senders(self):
        from gi.repository import GLib
        agent=PairingAgent.__new__(PairingAgent);agent.client=Mock();agent.handler=Mock()
        agent.client.bus.call_sync.return_value.unpack.return_value=(':1.bluez',)
        invocation=Mock()
        agent.dispatch(None,':1.stranger','/agent','org.bluez.Agent1','RequestConfirmation',GLib.Variant('(ou)',('/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF',123456)),invocation)
        agent.handler.assert_not_called();invocation.return_dbus_error.assert_called_once()
    def test_pin_validation(self):
        self.assertEqual(validate_pin('000123',True),123)
        self.assertEqual(validate_pin('aB12',False),'aB12')
        for text in ('-1','1000000','1.5','abc'):
            with self.assertRaises(ValueError):validate_pin(text,True)
        with self.assertRaises(ValueError):validate_pin('x'*17,False)

if __name__=='__main__':unittest.main()
