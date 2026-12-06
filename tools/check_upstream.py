"""Verify and prepare the six exact rootfs patches against a pinned checkout."""
from pathlib import Path
import argparse,json,subprocess
from rootfs import PROJECT,changes,sha

def verify(source,emit=False):
 source=Path(source).resolve();project=json.loads((PROJECT/'project.json').read_text())
 commit=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
 if commit!=project['upstream']['commit']:raise ValueError('Wrong upstream checkout')
 mapping={
  'opt/mu300/bin/mobile-data':'rootfs/overlay/opt/mu300/bin/mobile-data',
  'opt/mu300/bin/mu300-sysd':'rootfs/overlay/opt/mu300/bin/mu300-sysd',
  'www/luci-static/resources/view/mu300/locks.js':'openwrt/luci-app-mu300/htdocs/luci-static/resources/view/mu300/locks.js',
  'www/luci-static/resources/mu300/buttons.js':'openwrt/luci-app-mu300/htdocs/luci-static/resources/mu300/buttons.js',
  'usr/libexec/unisoc-modem/sms-forward':'openwrt/luci-app-mu300/root/usr/libexec/unisoc-modem/sms-forward',
  'usr/libexec/unisoc-modem/buttons.py':'openwrt/luci-app-mu300/root/usr/libexec/unisoc-modem/buttons.py'}
 originals={n:(source/p).read_bytes() for n,p in mapping.items()}
 plan=changes(originals,without_module=True)
 # Exercise idempotence on the generated image, without fuzzy patching.
 again=changes({n:plan[n][0] for n in originals},without_module=True)
 assert plan==again
 if emit:
  root=PROJECT/'.gpt/upstream-check/rootfs'
  for n,(data,mode) in plan.items():
   p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);p.chmod(mode)
 print('PASS pinned upstream and idempotent exact patches:',commit,len(plan),'files')
 return plan
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--emit',action='store_true');a=p.parse_args();verify(a.source,a.emit)
