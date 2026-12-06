import importlib.util, json, io, subprocess, unittest
from pathlib import Path
from unittest.mock import patch, Mock
T=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('power_tests',T/'power_cases.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
m=base.m

class NoticeTests(base.PowerTests):
    def test_notice_before_any_disconnect(self):
        def send(*args,**kw):
            self.assertFalse(self.commands)
            self.assertEqual(self.c.state['state'],'notifying')
            self.assertFalse(self.c.state.get('radio_restore'))
            return dict(sent=True,result='sent')
        with patch.object(m,'sleep_notice',side_effect=send) as sender:
            self.c.enter(self.cfg)
        sender.assert_called_once_with(True,'0')
        self.assertEqual(self.c.state['state'],'idle')
    def test_notification_failure_still_sleeps(self):
        with patch.object(m,'sleep_notice',return_value=dict(sent=False,result='timeout')):
            self.c.enter(self.cfg)
        self.assertEqual(self.c.state['state'],'idle')
    def test_notification_disabled_skips_send(self):
        cfg=dict(self.cfg,notify_before_sleep=False)
        with patch.object(m,'sleep_notice') as sender:self.c.enter(cfg)
        sender.assert_not_called();self.assertEqual(self.c.state['state'],'idle')
    def test_new_usb_cancels_without_disconnect(self):
        with patch.object(m,'usb_host',side_effect=[False,True]):self.c.enter(self.cfg)
        self.assertEqual(self.c.state['state'],'active');self.assertFalse(self.commands)
    def test_new_client_cancels_without_disconnect(self):
        with patch.object(m,'clients',side_effect=[0,1]):self.c.enter(self.cfg)
        self.assertFalse(self.commands)
    def test_wake_during_notification_cancels(self):
        with patch.object(m,'sleep_notice',side_effect=lambda *_:(self.run/'wake').touch()):self.c.enter(self.cfg)
        self.assertFalse(self.commands);self.assertEqual(self.c.state['state'],'active')
    def test_disable_during_notification_cancels(self):
        with patch.object(m,'sleep_notice',side_effect=lambda *_:m.atomic(self.conf,dict(self.cfg,enabled=False))):self.c.enter(self.cfg)
        self.assertFalse(self.commands);self.assertFalse(m.config()['enabled'])
    def test_new_idle_threshold_cancels(self):
        self.c.last_activity=m.time.monotonic()-601
        with patch.object(m,'sleep_notice',side_effect=lambda *_:m.atomic(self.conf,dict(self.cfg,battery_minutes=30))):self.c.enter(self.cfg)
        self.assertFalse(self.commands)
    def test_sim_change_during_send_cancels(self):
        data=iter(['0','1'])
        with patch.object(m,'uci',side_effect=lambda k:next(data) if k.endswith('data_sim') else '0'):self.c.enter(self.cfg)
        self.assertFalse(self.commands)
    def test_pending_dial_during_send_cancels(self):
        with patch.object(m,'wan_status',side_effect=[dict(up=True,pending=False),dict(up=False,pending=True)]):self.c.enter(self.cfg)
        self.assertFalse(self.commands)
    def test_stop_during_send_cancels(self):
        with patch.object(m,'sleep_notice',side_effect=lambda *_:setattr(self.c,'stopping',True)):self.c.enter(self.cfg)
        self.assertFalse(self.commands)
    def test_interrupted_notification_recovers_without_resend(self):
        self.c.state=dict(state='notifying');self.c.save()
        with patch.object(m,'sleep_notice') as send:self.c.tick()
        send.assert_not_called();self.assertFalse(self.commands);self.assertEqual(self.c.state['state'],'active')
    def test_test_api_only_sends_notice(self):
        with patch.object(m,'sleep_notice',return_value=dict(sent=True,result='sent')) as send:
            result=m.main(['notice-test'])
        self.assertTrue(result['ok']);send.assert_called_once_with(True,'0',test=True);self.assertFalse(self.commands)
    def test_upgrade_preserves_existing_policy(self):
        cfg=dict(self.cfg,battery_minutes=30);cfg.pop('notify_before_sleep');m.atomic(self.conf,cfg)
        actual=m.config();self.assertTrue(actual['notify_before_sleep']);self.assertEqual(actual['battery_minutes'],30)
    def test_notification_bool_is_strict(self):
        for v in (0,1,'true',None):
            with self.assertRaises(ValueError):m.validate(dict(self.cfg,notify_before_sleep=v))
    def test_button_defaults_prevent_single_click_toggle(self):
        self.assertEqual(m.validate_buttons({})['wifi_short'],'led')
        self.assertEqual(m.validate_buttons({})['wifi_double'],'band')
    def test_buttons_reject_arbitrary_commands(self):
        for v in ({'wifi_short':'reboot'},{'command':'reboot'},{'wifi_short':'poweroff'},{'double_ms':True},{'double_ms':249},{'double_ms':1001}):
            with self.assertRaises(ValueError):m.validate_buttons(v)
    def test_button_save_does_not_execute_actions(self):
        import io
        cfg=dict(m.BUTTON_DEFAULT,wifi_double='none')
        with patch.object(m,'BUTTON_CONF',self.run/'buttons.json'),patch.object(m.sys,'stdin',io.StringIO(json.dumps(dict(cfg,ubus_rpc_session='a'*32)))):
            self.assertTrue(m.main(['buttons-configure'])['ok'])
            self.assertEqual(m.main(['buttons-get'])['config'],cfg)
            self.assertNotIn('ubus_rpc_session',(self.run/'buttons.json').read_text())
        self.assertFalse(self.commands)
    def test_native_mode_preserves_custom_choices_and_executes_nothing(self):
        cfg=dict(m.BUTTON_DEFAULT,power_short='none',wifi_double='none')
        with patch.object(m,'BUTTON_CONF',self.run/'button-actions.json'):
            m.atomic(m.BUTTON_CONF,cfg)
            self.assertEqual(m.main(['buttons-get'])['mode'],'custom')
            self.assertEqual(m.main(['buttons-use-upstream'])['mode'],'upstream')
            self.assertFalse(m.BUTTON_CONF.exists())
            self.assertEqual(m.main(['buttons-get'])['config'],cfg)
            self.assertEqual(len(list(self.run.glob('button-actions.saved.*.json'))),1)
        self.assertFalse(self.commands)
    def test_new_button_install_uses_upstream(self):
        with patch.object(m,'BUTTON_CONF',self.run/'button-actions.json'):
            self.assertEqual(m.main(['buttons-get'])['mode'],'upstream')
        self.assertFalse(self.commands)
    def real_send(self,proc):
        with patch.object(m.Path,'is_file',return_value=True),patch.object(m.subprocess,'Popen',return_value=proc):
            # setUp normally mocks the sender itself; call its original definition.
            return original(True,'0',True)
    def test_sender_accepts_only_sanitized_result(self):
        p=Mock(returncode=0);p.communicate.return_value=(b'{"ok":true,"result":"sent","secret":"never-store"}',b'')
        r=self.real_send(p);self.assertTrue(r['sent']);self.assertNotIn('secret',json.dumps(r))
        request=json.loads(p.communicate.call_args.args[0]);self.assertEqual(request['test'],1)
        self.assertEqual(p.communicate.call_args.kwargs['timeout'],25)
    def test_sender_malformed_reply_is_failure(self):
        for output in (b'[]',b'{bad',b'{"ok":true,"result":"https://secret"}'):
            p=Mock(returncode=0);p.communicate.return_value=(output,b'')
            r=self.real_send(p);self.assertFalse(r['sent']);self.assertEqual(r['result'],'delivery_failed')
    def test_sender_timeout_kills_group_and_records(self):
        p=Mock(pid=12345);p.communicate.side_effect=[subprocess.TimeoutExpired('sender',25),(b'',b'')]
        with patch.object(m.os,'killpg',create=True) as kill,patch.object(m.signal,'SIGKILL',9,create=True):
            r=self.real_send(p)
        kill.assert_called_once();self.assertEqual(r['result'],'timeout');self.assertFalse(r['sent'])

# Capture before test setUp replaces this function with a network-free stub.
original=m.sleep_notice
if __name__=='__main__':unittest.main(verbosity=2)
