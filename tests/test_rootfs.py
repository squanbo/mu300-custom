import importlib.util,json,unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('rootfs',R/'tools/rootfs.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class RootfsTests(unittest.TestCase):
 def test_exact_context(self):
  data=b'a\nb\nc\n';patch='--- a/file\n+++ b/file\n@@ -1,3 +1,3 @@\n a\n-b\n+B\n c\n'
  self.assertEqual(m.apply_exact(data,patch),b'a\nB\nc\n')
  with self.assertRaises(ValueError):m.apply_exact(b'x\nb\nc\n',patch)
 def test_no_absolute_or_parent_paths(self):
  for name in ('/etc/shadow','../file','a/../../file'):
   with self.assertRaises(ValueError):m.safe_name(name)
 def test_live_root_refused(self):
  for path in ('/','/etc',R):
   with self.assertRaises(ValueError):m.staged_root(path)
 def test_all_patches_have_one_declared_path(self):
  for record in json.loads((R/'patches/rootfs/manifest.json').read_text()):
   text=(R/record['patch']).read_text(encoding='utf-8');self.assertEqual(text.count('--- a/'),1)
   self.assertIn('--- a/'+record['path']+'\n',text);self.assertIn('+++ b/'+record['path']+'\n',text)
