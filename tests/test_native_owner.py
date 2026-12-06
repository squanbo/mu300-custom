"""Exercise the patched upstream button RPC owner without calling UCI or hardware."""
from pathlib import Path
import contextlib,importlib.util,io,json,tempfile,unittest
from unittest.mock import patch
R=Path(__file__).resolve().parents[1]
class NativeOwner(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  source=R/'.gpt/upstream-check/rootfs/usr/libexec/unisoc-modem/buttons.py'
  if not source.exists():raise unittest.SkipTest('Run tools/check_upstream.py --emit for pinned-source integration tests')
  s=importlib.util.spec_from_file_location('native_buttons',source);cls.m=importlib.util.module_from_spec(s);s.loader.exec_module(cls.m)
 def setUp(self):
  area=R/'.gpt/native-owner-tests';area.mkdir(parents=True,exist_ok=True)
  self.tmp=tempfile.TemporaryDirectory(dir=area);self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  for name,value in [('ROOT',self.root),('model',lambda:'u30air'),('read_setting',lambda k,d:d)]:
   p=patch.object(self.m,name,value);p.start();self.addCleanup(p.stop)
 def get(self):
  out=io.StringIO()
  with patch.object(self.m.sys,'argv',['buttons','get']),contextlib.redirect_stdout(out):self.assertEqual(self.m.main(),0)
  return json.loads(out.getvalue())
 def test_new_install_keeps_upstream_owner(self):self.assertFalse(self.get()['custom_owner'])
 def test_saved_custom_actions_report_owner(self):
  p=self.root/'etc/mu300/button-actions.json';p.parent.mkdir(parents=True);p.write_text('{}')
  self.assertTrue(self.get()['custom_owner'])
 def test_custom_mode_rejects_competing_native_save_before_uci(self):
  p=self.root/'etc/mu300/button-actions.json';p.parent.mkdir(parents=True);p.write_text('{}')
  with patch.object(self.m,'call') as call:
   with self.assertRaisesRegex(ValueError,'custom_button_owner'):self.m.save('u30air',{},dict(double='none'))
  call.assert_not_called()
