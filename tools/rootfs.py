"""Prepare a staged rootfs using exact hashes; never operate on a live root."""
from pathlib import Path, PurePosixPath
import hashlib, json, re

PROJECT=Path(__file__).resolve().parents[1]
def sha(data):return hashlib.sha256(data).hexdigest()
def safe_name(name):
 p=PurePosixPath(name)
 if p.is_absolute() or not p.parts or any(x in ('..','.') for x in p.parts):raise ValueError('Unsafe path: '+name)
 return name
def mode(name):return 0o755 if name.startswith(('opt/','usr/bin/','usr/sbin/','usr/libexec/','etc/init.d/')) else 0o644

def apply_exact(data, patch):
 """One UTF-8 file per unified patch, with no offset/fuzz matching."""
 original=data.decode().splitlines(True);lines=patch.splitlines(True)
 out=[];cursor=0;i=0;hunks=0
 while i<len(lines):
  line=lines[i]
  if not line.startswith('@@ '):i+=1;continue
  m=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',line)
  if not m:raise ValueError('Invalid hunk')
  start=int(m[1])-1;oldn=int(m[2] or 1);newn=int(m[4] or 1)
  if start<cursor or start>len(original):raise ValueError('Invalid hunk position')
  out.extend(original[cursor:start]);cursor=start;i+=1;a=b=0
  while i<len(lines) and not lines[i].startswith('@@ '):
   p=lines[i];i+=1
   if not p or p.startswith('\\'):raise ValueError('Unsupported patch line')
   if p[0] in ' -':
    if cursor>=len(original) or original[cursor]!=p[1:]:raise ValueError('Patch context mismatch')
    cursor+=1;a+=1
   if p[0] in ' +':out.append(p[1:]);b+=1
   if p[0] not in ' +-':raise ValueError('Invalid patch operation')
  if (a,b)!=(oldn,newn):raise ValueError('Hunk length mismatch')
  hunks+=1
 if not hunks:raise ValueError('No patch hunks')
 out.extend(original[cursor:]);return ''.join(out).encode()

def module_files(directory, receipt, profile='sa-pacing', experimental=False):
 """Use a complete CI-built pair; never mix a new eth module with an old core."""
 directory=Path(directory);target=json.loads((PROJECT/'reference/target.json').read_text())
 r=json.loads(Path(receipt).read_text(encoding='utf-8'))
 for k in ('source_commit','kernel_release','config_sha256'):
  if r.get(k)!=target.get(k):raise ValueError('Module receipt mismatch: '+k)
 if r.get('kernel_source_commit')!=target['reference_kernel_source_commit']:raise ValueError('Kernel/BTF reference mismatch')
 if profile not in ('upstream','sa-pacing'):raise ValueError('Unknown SIPA test profile')
 expected=r.get('profiles',{}).get(profile,{})
 if set(expected)!=set(target['required_modules']):raise ValueError('Incomplete SIPA module pair')
 validated=target.get('validated_modules',{}).get(profile)
 if validated!=expected and not experimental:raise ValueError('Device validation pending; explicit experimental build required')
 plan={}
 for name,h in expected.items():
  data=(directory/name).read_bytes()
  if sha(data)!=h:raise ValueError('Module checksum mismatch: '+name)
  if data[:6]!=b'\x7fELF\x02\x01' or data[18:20]!=b'\xb7\x00':raise ValueError('Expected ARM64 ELF module: '+name)
  magic=re.findall(rb'(?:^|\x00)vermagic=([^\x00]*)',data)
  if not magic or any(v.decode()!=target['expected_vermagic'] for v in magic):raise ValueError('Module vermagic mismatch: '+name)
  plan['lib/modules/'+target['kernel_release']+'/'+name]=(data,0o644)
 return plan

def changes(source_files, module=None, without_module=False,receipt=None,profile='sa-pacing',experimental=False):
 """Return path -> (bytes, mode), after checking every source before any write."""
 plan={}
 for item in json.loads((PROJECT/'patches/rootfs/manifest.json').read_text()):
  n=safe_name(item['path']);data=source_files[n]
  if sha(data)==item['after_sha256']:patched=data
  else:
   if sha(data)!=item['before_sha256']:raise ValueError('Base changed; rebase patch first: '+n)
   patched=apply_exact(data,(PROJECT/item['patch']).read_text(encoding='utf-8'))
  if sha(patched)!=item['after_sha256']:raise ValueError('Patched checksum mismatch: '+n)
  plan[n]=(patched,mode(n))
 for p in (PROJECT/'overlay').rglob('*'):
  if p.is_symlink():raise ValueError('Unexpected overlay symlink')
  if p.is_file():
   n=safe_name(p.relative_to(PROJECT/'overlay').as_posix());plan[n]=(p.read_bytes(),mode(n))
 if not without_module:
  if module is None or receipt is None:raise ValueError('Matching paired modules and build receipt required')
  plan.update(module_files(module,receipt,profile,experimental))
 return plan

def staged_root(root):
 root=Path(root).resolve();area=(PROJECT/'.gpt').resolve()
 if not root.is_relative_to(area) or root==area:raise ValueError('Rootfs must be a dedicated directory under this project .gpt/')
 if root.is_symlink():raise ValueError('Symlink rootfs refused')
 return root

def prepare(root,module=None,without_module=False,check=False,receipt=None,profile='sa-pacing',experimental=False):
 root=staged_root(root)
 items=json.loads((PROJECT/'patches/rootfs/manifest.json').read_text())
 source={i['path']:(root/i['path']).read_bytes() for i in items}
 plan=changes(source,module,without_module,receipt,profile,experimental)
 links=json.loads((PROJECT/'symlinks.json').read_text())
 if check:return plan
 # Resolve each target before writing, to reject paths escaping via a symlink.
 for n in [*plan,*links]:
  safe_name(n)
  if not (root/n).parent.resolve().is_relative_to(root):raise ValueError('Symlink escape: '+n)
 for n,(data,permissions) in plan.items():
  p=root/n;p.parent.mkdir(parents=True,exist_ok=True)
  if p.is_symlink():raise ValueError('Symlink file refused: '+n)
  p.write_bytes(data);p.chmod(permissions)
 for n,target in links.items():
  p=root/n;p.parent.mkdir(parents=True,exist_ok=True)
  if p.is_symlink():
   if p.readlink().as_posix()!=target:raise ValueError('Existing link differs: '+n)
  elif p.exists():raise ValueError('Existing non-link: '+n)
  else:p.symlink_to(target)
 return plan

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True)
 p.add_argument('--module-dir',type=Path);p.add_argument('--receipt',type=Path);p.add_argument('--profile',choices=['upstream','sa-pacing'],default='sa-pacing');p.add_argument('--experimental',action='store_true')
 p.add_argument('--without-module',action='store_true',help='Only for source/fixture tests; not a deployable SA build')
 p.add_argument('--check',action='store_true');a=p.parse_args()
 plan=prepare(a.root,a.module_dir,a.without_module,a.check,a.receipt,a.profile,a.experimental);print('Verified files:',len(plan))
