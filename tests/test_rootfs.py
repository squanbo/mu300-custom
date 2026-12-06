import importlib.util,json,unittest,tempfile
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

class ModulePairTests(unittest.TestCase):
 def setUp(self):
  area=R/'.gpt/module-tests';area.mkdir(parents=True,exist_ok=True)
  self.tmp=tempfile.TemporaryDirectory(dir=area);self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.target=json.loads((R/'reference/target.json').read_text())
  self.receipt=self.root/'receipt.json';self.hashes={}
  for name in ('sipa-core.ko','sipa_eth.ko'):
   data=bytearray(64);data[:6]=b'\x7fELF\x02\x01';data[18:20]=b'\xb7\x00'
   data=bytes(data)+b'\x00vermagic='+self.target['expected_vermagic'].encode()+b'\x00'+name.encode()
   (self.root/name).write_bytes(data);self.hashes[name]=m.sha(data)
  self.value={k:self.target[k] for k in ('source_commit','kernel_release','config_sha256')}
  self.value.update(kernel_source_commit=self.target['reference_kernel_source_commit'],profiles={'sa-pacing':self.hashes})
  self.write()
 def write(self):self.receipt.write_text(json.dumps(self.value))
 def test_unvalidated_pair_requires_explicit_trial(self):
  with self.assertRaisesRegex(ValueError,'Device validation pending'):m.module_files(self.root,self.receipt)
  self.assertEqual(len(m.module_files(self.root,self.receipt,experimental=True)),2)
 def test_missing_core_is_refused(self):
  del self.value['profiles']['sa-pacing']['sipa-core.ko'];self.write()
  with self.assertRaisesRegex(ValueError,'Incomplete'):m.module_files(self.root,self.receipt,experimental=True)
 def test_changed_binary_is_refused(self):
  (self.root/'sipa-core.ko').write_bytes(b'old core')
  with self.assertRaisesRegex(ValueError,'checksum'):m.module_files(self.root,self.receipt,experimental=True)
 def test_wrong_source_and_kernel_reference_are_refused(self):
  self.value['source_commit']='wrong';self.write()
  with self.assertRaisesRegex(ValueError,'source_commit'):m.module_files(self.root,self.receipt,experimental=True)
  self.value['source_commit']=self.target['source_commit'];self.value['kernel_source_commit']='wrong';self.write()
  with self.assertRaisesRegex(ValueError,'Kernel/BTF'):m.module_files(self.root,self.receipt,experimental=True)
 def test_non_arm64_module_is_refused_even_with_matching_hash(self):
  p=self.root/'sipa-core.ko';b=bytearray(p.read_bytes());b[18:20]=b'\x3e\x00';p.write_bytes(b)
  self.hashes[p.name]=m.sha(b);self.write()
  with self.assertRaisesRegex(ValueError,'ARM64'):m.module_files(self.root,self.receipt,experimental=True)
