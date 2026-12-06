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

def changes(source_files, module=None, without_module=False):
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
  if module is None:raise ValueError('Matching validated module required')
  data=Path(module).read_bytes();target=json.loads((PROJECT/'reference/target.json').read_text())
  if sha(data)!=target['validated_module_sha256']:raise ValueError('Module differs from validated target; review target.json and ABI first')
  plan['lib/modules/'+target['kernel_release']+'/sipa_eth.ko']=(data,0o644)
 return plan

def staged_root(root):
 root=Path(root).resolve();area=(PROJECT/'.gpt').resolve()
 if not root.is_relative_to(area) or root==area:raise ValueError('Rootfs must be a dedicated directory under this project .gpt/')
 if root.is_symlink():raise ValueError('Symlink rootfs refused')
 return root

def prepare(root,module=None,without_module=False,check=False):
 root=staged_root(root)
 items=json.loads((PROJECT/'patches/rootfs/manifest.json').read_text())
 source={i['path']:(root/i['path']).read_bytes() for i in items}
 plan=changes(source,module,without_module)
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
 p.add_argument('--module',type=Path);p.add_argument('--without-module',action='store_true',help='Only for source/fixture tests; not a deployable SA build')
 p.add_argument('--check',action='store_true');a=p.parse_args()
 plan=prepare(a.root,a.module,a.without_module,a.check);print('Verified files:',len(plan))
