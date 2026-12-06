import contextlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
T=ROOT/'.gpt/tests'
T.mkdir(parents=True,exist_ok=True)
spec=importlib.util.spec_from_file_location('mu300_power',ROOT/'overlay/usr/lib/mu300-power/mu300_power.py')
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

class PowerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.temp.cleanup)
        self.run=Path(self.temp.name)/'run'
        self.conf=Path(self.temp.name)/'config.json'
        for name,value in [('RUN',self.run),('CONF',self.conf)]:
            p=patch.object(m,name,value);p.start();self.addCleanup(p.stop)
        self.patches={}
        def fake_execute(args,*a,**kw):
            self.commands.append((args,kw))
            if self.fail_command and self.fail_command in args: raise RuntimeError('simulated command failure')
            return ''
        self.commands=[];self.fail_command=None
        replacements=dict(execute=fake_execute,supply=lambda:(False,80),usb_host=lambda:False,
                          clients=lambda:0,busy_platform=lambda:False,wifi_up=lambda:True,
                          wan_status=lambda:dict(up=True,pending=False),
                          uci=lambda key:'0',service_running=lambda:True,
                          sleep_notice=lambda *_a,**_kw:dict(sent=True,result='sent'),
                          lock=lambda *_a,**_kw:contextlib.nullcontext())
        for name,value in replacements.items():
            p=patch.object(m,name,value);self.patches[name]=p.start();self.addCleanup(p.stop)
        self.cfg=dict(m.DEFAULT,enabled=True)
        m.atomic(self.conf,self.cfg)
        # A fresh CI runner may have less than ten minutes of uptime. Model a
        # completed idle interval relative to now, not relative to system boot.
        self.c=m.Controller();self.c.last_activity=m.time.monotonic()-3600
    def commands_flat(self): return [a for a,_ in self.commands]
    def idle_state(self,**extra):
        self.c.state=dict(state='idle',wifi_restore=True,radio_restore=True,wan_restore=True,sim_slot=1,**extra)
        self.c.save()
    def test_default_disabled(self): self.assertFalse(m.DEFAULT['enabled'])
    def test_profile(self):
        self.assertEqual(m.policy(self.cfg,True,80),('plugged',0))
        self.assertEqual(m.policy(self.cfg,False,10),('saver',5))
        self.assertEqual(m.policy(self.cfg,False,80),('battery',10))
    def test_reject_unknown_config(self):
        with self.assertRaises(ValueError):m.validate(dict(self.cfg,radio_mode='lte'))
    def test_reject_boolean_minutes(self):
        with self.assertRaises(ValueError):m.validate(dict(self.cfg,battery_minutes=True))
    def test_reject_string_enable(self):
        with self.assertRaises(ValueError):m.validate(dict(self.cfg,enabled='true'))
    def test_reject_range(self):
        for n in [-1,1441,1.5]:
            with self.assertRaises(ValueError):m.validate(dict(self.cfg,battery_minutes=n))
    def test_usb_protects(self):
        with patch.object(m,'usb_host',return_value=True):self.c.tick()
        self.assertFalse(self.commands)
    def test_client_protects(self):
        with patch.object(m,'clients',return_value=1):self.c.tick()
        self.assertFalse(self.commands)
    def test_unknown_client_state_protects(self):
        with patch.object(m,'clients',return_value=None):self.c.tick()
        self.assertFalse(self.commands)
    def test_sim_transaction_protects(self):
        with patch.object(m,'busy_platform',return_value=True):self.c.tick()
        self.assertFalse(self.commands)
    def test_plugged_default_never_sleeps(self):
        with patch.object(m,'supply',return_value=(True,90)):self.c.tick()
        self.assertFalse(self.commands)
    def test_enter_order_and_intent(self):
        self.c.enter(self.cfg)
        self.assertEqual(self.commands_flat(),[['/sbin/wifi','down'],['/sbin/ifdown','wan'],['/opt/mu300/bin/mobile-data','power-suspend']])
        self.assertEqual(self.c.state['state'],'idle')
        self.assertTrue(json.loads((self.run/'state.json').read_text(encoding='utf-8'))['radio_restore'])
    def test_manual_wan_down_remains_down(self):
        with patch.object(m,'wan_status',return_value=dict(up=False,pending=False)):
            self.c.enter(self.cfg);self.c.restore('wake')
        self.assertNotIn(['/sbin/ifup','wan'],self.commands_flat())
        self.assertNotIn(['/sbin/ifdown','wan'],self.commands_flat())
    def test_disconnected_autostart_wan_is_restored(self):
        with patch.object(m,'wan_status',return_value=dict(up=False,autostart=True,pending=False)):
            self.c.enter(self.cfg);self.c.restore('wake')
        self.assertIn(['/sbin/ifdown','wan'],self.commands_flat())
        self.assertIn(['/sbin/ifup','wan'],self.commands_flat())
    def test_suspend_uses_snapshotted_sim(self):
        self.c.enter(self.cfg)
        self.assertEqual(self.commands[-1][1]['env']['MU300_SIM_SLOT'],'0')
    def test_manual_wifi_down_is_not_started(self):
        with patch.object(m,'wifi_up',return_value=False):
            self.c.enter(self.cfg);self.c.restore('wake')
        self.assertNotIn(['/sbin/wifi','up'],self.commands_flat())
    def test_wifi_only_preserves_modem(self):
        cfg=dict(self.cfg,radio_off=False);m.atomic(self.conf,cfg)
        self.c.enter(cfg);self.c.restore('wake')
        self.assertEqual(self.commands_flat(),[['/sbin/wifi','down']])
    def test_suspend_failure_rolls_back(self):
        self.fail_command='power-suspend'
        with self.assertRaises(RuntimeError): self.c.enter(self.cfg)
        self.assertIn(['/opt/mu300/bin/mobile-data','power-resume'],self.commands_flat())
        self.assertIn(['/sbin/ifup','wan'],self.commands_flat())
        self.assertEqual(self.c.state['state'],'active')
    def test_restore_order_and_saved_sim(self):
        self.idle_state()
        with patch.object(m,'wifi_up',side_effect=[False,True]):self.c.restore('wake')
        self.assertEqual(self.commands_flat(),[['/sbin/wifi','up'],['/opt/mu300/bin/mobile-data','power-resume'],['/sbin/ifup','wan']])
        self.assertEqual(self.commands[1][1]['env']['MU300_SIM_SLOT'],'1')
    def test_resume_failure_retains_owner_and_no_dial(self):
        self.idle_state();self.fail_command='power-resume';self.c.restore('wake')
        self.assertEqual(self.c.state['state'],'waking')
        self.assertTrue(self.c.state['radio_restore'])
        self.assertNotIn(['/sbin/ifup','wan'],self.commands_flat())
        self.assertIn('error',self.c.state)
    def test_partial_wake_retries_only_remaining(self):
        self.idle_state();self.fail_command='power-resume';self.c.restore('first')
        self.commands=[];self.fail_command=None;self.c.restore('retry')
        self.assertNotIn(['/sbin/wifi','up'],self.commands_flat())
        self.assertEqual(self.c.state['state'],'active')
    def test_disable_restores(self):
        self.idle_state();m.atomic(self.conf,dict(self.cfg,enabled=False));self.c.tick()
        self.assertEqual(self.c.state['state'],'active')
    def test_config_error_restores(self):
        self.idle_state();self.conf.write_text('{bad')
        with self.assertRaises(ValueError):self.c.tick()
        self.assertEqual(self.c.state['state'],'active')
    def test_no_sleep_profile_restores(self):
        self.idle_state()
        with patch.object(m,'supply',return_value=(True,80)):self.c.tick()
        self.assertEqual(self.c.state['state'],'active')
    def test_usb_wakes(self):
        self.idle_state()
        with patch.object(m,'usb_host',return_value=True):self.c.tick()
        self.assertEqual(self.c.state['state'],'active')
    def test_key_wakes(self):
        self.idle_state();(self.run/'wake').touch();self.c.tick()
        self.assertEqual(self.c.state['state'],'active')
        self.assertFalse((self.run/'wake').exists())
    def test_plugged_edge_wakes(self):
        self.idle_state();self.c.last_plugged=False
        m.atomic(self.conf,dict(self.cfg,plugged_minutes=10))
        with patch.object(m,'supply',return_value=(True,80)):self.c.tick()
        self.assertEqual(self.c.state['state'],'active')
    def test_pending_dial_no_changes(self):
        with patch.object(m,'wan_status',return_value=dict(up=False,pending=True)):
            with self.assertRaises(RuntimeError):self.c.enter(self.cfg)
        self.assertFalse(self.commands)
    def test_dual_standby_no_changes(self):
        with patch.object(m,'uci',side_effect=lambda key:'1' if key.endswith('dual_standby') else '0'):
            with self.assertRaises(RuntimeError):self.c.enter(self.cfg)
        self.assertFalse(self.commands)
    def test_wake_request_does_not_touch_radio(self):
        self.assertTrue(m.main(['request-wake'])['ok'])
        self.assertTrue((self.run/'wake').exists());self.assertFalse(self.commands)
    def test_key_falls_back_when_daemon_is_absent(self):
        with patch.object(m,'service_running',return_value=False),patch.object(m.subprocess,'Popen') as spawn:
            self.assertTrue(m.main(['request-wake'])['ok'])
            self.assertEqual(spawn.call_args[0][0][-1],'wake')
        self.assertFalse(self.commands)
    def test_standalone_wake_without_daemon(self):
        self.idle_state()
        with patch.object(m,'service_running',return_value=False):result=m.main(['wake'])
        self.assertEqual(result['status']['state'],'active')
        self.assertIn(['/opt/mu300/bin/mobile-data','power-resume'],self.commands_flat())
    def test_reload_completed_standalone_wake(self):
        self.idle_state()
        m.atomic(self.run/'state.json',dict(state='active',reason='standalone'))
        self.c.tick()
        self.assertEqual(self.c.state['state'],'active')
    def test_disabled_does_not_probe_radios(self):
        m.atomic(self.conf,dict(self.cfg,enabled=False))
        with patch.object(self.c,'inputs',side_effect=AssertionError('must not probe')):self.c.tick()
        self.assertFalse(self.commands)
    def test_luci_metadata_configure_without_token_storage(self):
        import io
        request=dict(self.cfg,ubus_rpc_session='a'*32)
        with patch.object(m.sys,'stdin',io.StringIO(json.dumps(request))):result=m.main(['configure'])
        self.assertTrue(result['ok']);self.assertEqual(m.config(),self.cfg)
        self.assertNotIn('ubus_rpc_session',self.conf.read_text())
        self.assertFalse(self.commands)
    def test_luci_metadata_keeps_config_whitelist(self):
        import io
        request=dict(self.cfg,ubus_rpc_session='a'*32,command='reboot')
        with patch.object(m.sys,'stdin',io.StringIO(json.dumps(request))):
            with self.assertRaises(ValueError):m.main(['configure'])
        self.assertFalse(self.commands)

if __name__=='__main__':unittest.main(verbosity=2)
