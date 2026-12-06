"""Merge this overlay into a clean release, then use upstream's OTA generator.

Inputs are extracted complete releases, not live router snapshots. Run on Linux.
No package is installed and no router is contacted.
"""
from pathlib import Path
import argparse,copy,hashlib,io,json,shutil,sys,tarfile
from rootfs import PROJECT,changes,safe_name,sha
from boot_modules import replace_modules

def raw(v):return (json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode()
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--base-release',type=Path,required=True,help='Exact current release for OTA base identity')
 p.add_argument('--new-release',type=Path,required=True,help='Clean target upstream release')
 p.add_argument('--backend',type=Path,required=True,help='Trusted extracted upstream tools/backend with generator/ and engine.py')
 p.add_argument('--module-dir',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
 p.add_argument('--profile',choices=['upstream','sa-pacing'],default='sa-pacing');p.add_argument('--experimental',action='store_true')
 p.add_argument('--output',type=Path,required=True)
 a=p.parse_args();project=json.loads((PROJECT/'project.json').read_text())
 target=json.loads((PROJECT/'reference/target.json').read_text())
 meta=json.loads((a.new_release/'desktop/release.json').read_text())
 if meta['source_commit']!=project['upstream']['commit']:raise ValueError('Target source_commit differs; rebase and update project.json first')
 if meta['kernel_release']!=target['kernel_release']:raise ValueError('Target kernel differs; rebuild and validate module ABI first')
 if meta.get('kernel_source_commit')!=target['reference_kernel_source_commit']:
  raise ValueError('This module pair targets the old reference Image; a full new Image needs its own verified build receipt')
 required=json.loads((PROJECT/'patches/rootfs/manifest.json').read_text());names={r['path'] for r in required}
 originals={}
 with tarfile.open(a.new_release/'payload/mu300-openwrt.tar.gz','r|gz') as src:
  for info in src:
   n=info.name.removeprefix('./')
   if n in names:
    if not info.isfile():raise ValueError('Expected regular file: '+n)
    originals[n]=src.extractfile(info).read()
 if set(originals)!=names:raise ValueError('Target release is missing required platform files')
 payload=changes(originals,a.module_dir,receipt=a.receipt,profile=a.profile,experimental=a.experimental)
 meta=copy.deepcopy(meta)
 for k in ('image_version','private_version','package_name'):meta[k]+='-squanbo'+project['version'].replace('.','')
 meta['custom_project']={'repository':'https://github.com/squanbo/mu300-custom','version':project['version'],'features':project['features'],'profile':a.profile,'device_validation':'pending' if a.experimental else 'verified'}
 payload['etc/mu300/release.json']=(raw(meta),0o644)
 links=json.loads((PROJECT/'symlinks.json').read_text())
 stage=PROJECT/'.gpt/ota/target-release'
 if stage.exists():raise ValueError('Stage already exists; use a fresh .gpt/ota directory after reviewing previous output')
 (stage/'payload').mkdir(parents=True);(stage/'desktop').mkdir()
 found=set();directories=set();pending_parents=set()
 for n in [*payload,*links]:
  safe_name(n)
  for parent in Path(n).parents:
   if parent.as_posix()!='.':pending_parents.add(parent.as_posix())
 def parent_dirs(dst,name):
  for d in sorted((x for x in pending_parents if name.startswith(x+'/')),key=lambda s:s.count('/')):
   if d not in directories:
    i=tarfile.TarInfo('./'+d);i.type=tarfile.DIRTYPE;i.mode=0o755;dst.addfile(i);directories.add(d)
 with tarfile.open(a.new_release/'payload/mu300-openwrt.tar.gz','r|gz') as src,tarfile.open(stage/'payload/mu300-openwrt.tar.gz','w:gz',compresslevel=3) as dst:
  for info in src:
   n=info.name.removeprefix('./')
   if info.isdir():
    if n in directories:continue
    directories.add(n)
   if n in payload:
    data,permissions=payload[n];found.add(n);i=copy.copy(info);i.size=len(data);i.mode=permissions;i.type=tarfile.REGTYPE;i.linkname='';dst.addfile(i,io.BytesIO(data))
   elif n in links:
    found.add(n);i=copy.copy(info);i.type=tarfile.SYMTYPE;i.linkname=links[n];i.size=0;i.mode=0o777;dst.addfile(i)
   else:dst.addfile(info,src.extractfile(info) if info.isfile() else None)
  for n in sorted(set(payload)-found):
   parent_dirs(dst,n);data,permissions=payload[n];i=tarfile.TarInfo('./'+n);i.size=len(data);i.mode=permissions;dst.addfile(i,io.BytesIO(data))
  for n in sorted(set(links)-found):
   parent_dirs(dst,n);i=tarfile.TarInfo('./'+n);i.type=tarfile.SYMTYPE;i.linkname=links[n];i.mode=0o777;dst.addfile(i)
 sys.path.insert(0,str(a.backend.resolve()))
 import boot
 pair={Path(n).name:data for n,(data,_) in payload.items() if n.startswith('lib/modules/')}
 image=replace_modules((a.new_release/'payload/boot-linux.img').read_bytes(),pair,boot)
 (stage/'payload/boot-linux.img').write_bytes(image)
 shutil.copyfile(a.new_release/'payload/busybox',stage/'payload/busybox')
 (stage/'desktop/release.json').write_bytes(raw(meta))
 manifest=json.loads((a.new_release/'desktop/manifest.json').read_text())
 for group in ('magisk','desktop'):
  for n in ('payload/mu300-openwrt.tar.gz','payload/boot-linux.img','desktop/release.json'):
   if n in manifest[group]:manifest[group][n]=sha((stage/n).read_bytes())
 (stage/'desktop/manifest.json').write_bytes(raw(manifest))
 sys.path.insert(0,str(a.backend.resolve()))
 from generator import ota_package,resources
 import engine
 resources.resource=lambda n:a.backend/n
 a.output.parent.mkdir(parents=True,exist_ok=True)
 report=ota_package.analyze(a.base_release,stage,output=a.output)
 if not report['can_export'] or report['blockers']:raise ValueError(report['blockers'])
 with engine.Patch(a.output) as package:
  for n,(data,_) in payload.items():
   if n=='etc/mu300/release.json':continue
   if package.release_index['release']['entries'][n]['sha256']!=sha(data):raise ValueError('Release index mismatch: '+n)
  details=dict(file=a.output.name,sha256=sha(a.output.read_bytes()),base=package.manifest['base_version'],target=package.manifest['target_version'],operations=[o['path'] for o in package.manifest['operations']])
 (a.output.parent/(a.output.name+'.sha256')).write_text(details['sha256']+'  '+a.output.name+'\n')
 (PROJECT/'.gpt/ota/report.json').write_bytes(raw(details))
 print(json.dumps(details,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
