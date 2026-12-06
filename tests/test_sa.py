import contextlib,importlib.util,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
T=ROOT/'.gpt/sa-tests'
T.mkdir(parents=True,exist_ok=True)
s=importlib.util.spec_from_file_location('pacing',ROOT/'overlay/usr/lib/sa-pacing/sa_pacing.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Backend(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=T);self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for name,value in dict(PARAM=self.root/'params',VERSION=self.root/'version',CONF=self.root/'config.json').items():
            p=patch.object(m,name,value);p.start();self.addCleanup(p.stop)
        p=patch.object(m,'lock',lambda:contextlib.nullcontext());p.start();self.addCleanup(p.stop)
        m.PARAM.mkdir();m.VERSION.write_text('sa-pacing-0.1.0\n')
        self.old=dict(sa_gap_us=0,sa_pace_min=64,sa_pace_max=1300,sa_prev_max=1200)
        for name,value in self.old.items():(m.PARAM/name).write_text(str(value))
    def test_get_tracks_runtime(self):
        self.assertFalse(m.get()['enabled']);m.write('sa_gap_us',1000);self.assertTrue(m.get()['enabled'])
    def test_enable_preset(self):
        result=m.apply(True,False);self.assertEqual(result['parameters'],m.ON)
        self.assertEqual(result['config'],dict(enabled=True,restore_on_boot=False))
    def test_off_immediate_and_preserves_lengths(self):
        m.write('sa_gap_us',1000);result=m.apply(False,True)
        self.assertEqual(result['parameters'],self.old)
        self.assertEqual(result['config'],dict(enabled=False,restore_on_boot=True))
    def test_bad_types_never_write(self):
        for a,b in [('true',False),(True,1),(None,False)]:
            with self.assertRaises(ValueError):m.apply(a,b)
        self.assertEqual(m.parameters(),self.old)
    def test_missing_module_is_disabled(self):
        m.VERSION.unlink();self.assertFalse(m.get()['available'])
        with self.assertRaises(OSError):m.apply(True,False)
        self.assertFalse(m.CONF.exists())
    def test_wrong_module_is_disabled(self):
        m.VERSION.write_text('stock');self.assertFalse(m.get()['available'])
    def test_config_failure_rolls_back_runtime(self):
        with patch.object(m,'save',side_effect=OSError('fixture full')):
            with self.assertRaises(OSError):m.apply(True,True)
        self.assertEqual(m.parameters(),self.old);self.assertFalse(m.CONF.exists())
    def test_write_failure_restores_all_fields(self):
        original=m.write
        def once(name,value):
            if name=='sa_pace_max' and value==1400:raise OSError('fixture parameter rejected')
            original(name,value)
        with patch.object(m,'write',side_effect=once):
            with self.assertRaises(OSError):m.apply(True,False)
        self.assertEqual(m.parameters(),self.old)
    def test_boot_disabled_does_not_change_driver(self):
        self.assertTrue(m.restore()['skipped']);self.assertEqual(m.parameters(),self.old)
    def test_boot_enabled_restores_on(self):
        m.save(dict(enabled=True,restore_on_boot=True));m.restore();self.assertEqual(m.parameters(),m.ON)
    def test_boot_enabled_restores_off(self):
        m.write('sa_gap_us',1000);m.save(dict(enabled=False,restore_on_boot=True));m.restore()
        self.assertEqual(m.parameters()['sa_gap_us'],0)
    def test_invalid_saved_config_is_not_silently_used(self):
        m.CONF.write_text('{"enabled":"true","restore_on_boot":true}')
        with self.assertRaises(ValueError):m.apply(True,False)
        self.assertEqual(m.parameters(),self.old)
    def test_cli_rejects_unknown_fields(self):
        import io
        with patch.object(sys,'stdin',io.StringIO('{"enabled":true,"restore_on_boot":false,"command":"reboot"}')):
            with self.assertRaises(ValueError):m.main(['set'])
        self.assertEqual(m.parameters(),self.old)
    def test_luci_session_metadata_is_not_config(self):
        import io
        request=dict(enabled=True,restore_on_boot=True,ubus_rpc_session='a'*32)
        with patch.object(sys,'stdin',io.StringIO(json.dumps(request))):result=m.main(['set'])
        self.assertTrue(result['enabled'])
        self.assertNotIn('ubus_rpc_session',json.loads(m.CONF.read_text()))
    def test_luci_metadata_does_not_allow_other_unknown_keys(self):
        import io
        request=dict(enabled=True,restore_on_boot=False,ubus_rpc_session='a'*32,command='reboot')
        with patch.object(sys,'stdin',io.StringIO(json.dumps(request))):
            with self.assertRaises(ValueError):m.main(['set'])
        self.assertEqual(m.parameters(),self.old)
if __name__=='__main__':unittest.main(verbosity=2)
