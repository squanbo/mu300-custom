"""Hermetic tests on the router: fake sysroot, keys, radios, LED and senders."""
from pathlib import Path
import json, os, subprocess, time, shutil, argparse
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--rootfs',type=Path,required=True)
args=parser.parse_args()
T=ROOT/'.gpt/device-fixtures'
T.mkdir(parents=True,exist_ok=True)
shutil.copyfile(args.rootfs/'opt/mu300/bin/mu300-sysd',T/'sysd')
shutil.copyfile(args.rootfs/'usr/libexec/unisoc-modem/power-sleep-notify',T/'notifier')
def raw(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(v)
def exe(p,v):raw(p,'#!/bin/sh\n'+v+'\n');p.chmod(0o755)
cases=[('power-wake','idle','116 short','',{},True,False),
       ('wifi-wake','idle','138 short','',{},True,False),
       ('wifi-held-wake','idle','138 long','',{},True,False),
       ('notify-wake','notifying','138 short','',{},True,False),
       ('entry-wake','entering','116 short','',{},True,False),
       ('waking-wake','waking','138 short','',{},True,False),
       ('wifi-single','active','138 short','',{},False,False),
       ('wifi-double','active','138 short','138 short',{},False,True),
       ('double-disabled','active','138 short','138 short',{'wifi_double':'none'},False,False),
       ('single-configured','active','138 short','',{'wifi_short':'band'},False,True)]
for name,state,first,second,cfg,wake,band in cases:
 d=T/'tests'/name
 if d.exists():shutil.rmtree(d)
 trace=d/'trace';bin=d/'bin';bin.mkdir(parents=True,exist_ok=True)
 raw(d/'proc/uptime','10000.00 0\n');raw(d/'etc/openwrt_release','test\n')
 raw(d/'etc/mu300/button-actions.json',json.dumps(cfg));raw(d/'run/mu300-power/state.json',json.dumps({'state':state}))
 exe(bin/'mu300-device','echo u30air')
 for cmd in ('mu300-power','mu300-led','mu300-wifi-band','wifi','poweroff','systemctl','ubus','logger'):
  exe(bin/cmd,'printf "%s %s\\n" "'+cmd+'" "$*" >> "$TRACE"\nexit 0')
 exe(bin/'fake-keys',"printf '%s\\n' '"+first+"'\n"+("printf '%s\\n' '"+second+"'\n" if second else '')+'sleep 1')
 env=dict(os.environ,MU300_SYSROOT=str(d),MU300_RUN=str(d/'run'),MU300_KEYS_BIN=str(bin/'fake-keys'),MU300_SYSD_PARTS='keys',MU300_SYSD_ONCE='1',MU300_SYSD_LOG=str(d/'log'),TRACE=str(trace),PATH=str(bin)+':/usr/sbin:/usr/bin:/sbin:/bin')
 r=subprocess.run(['ucode',str(T/'sysd')],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=8)
 assert r.returncode==0,(name,r.stderr.decode())
 text=trace.read_text() if trace.exists() else ''
 assert ('mu300-wifi-band toggle' in text)==band,(name,text)
 assert ('button wake requested:' in (d/'log').read_text() if (d/'log').exists() else False)==wake,(name,text)
 if wake:assert (d/'run/mu300-power/wake').exists() and 'wifi down' not in text and 'poweroff ' not in text,(name,text)
 print('PASS',name)

# Test the sender wrapper with jshn and fake engine functions; no network call.
d=T/'tests/sender'
if d.exists():shutil.rmtree(d)
d.mkdir(parents=True,exist_ok=True)
stub=d/'engine'
raw(stub,''' . /usr/share/libubox/jshn.sh
BASE=$FIXTURE; ROOT_POOL=$FIXTURE; ROOT_RESULT=$FIXTURE/result
ensure_base() { return 0; }
read_mode() { forward_mode=${MODE:-shared}; }
select_profile() { profile=$1; }
load_config() { enabled=${ENABLED:-1}; webhook_timeout=12; template_language=zh; }
test_gate() { return 0; }
load_state() { :; }
read_result() { last_result=idle; }
deliver() { printf '%s|%s|%s\\n' "$1" "$2" "$3" >> "$FIXTURE/sent"; DELIVER_RESULT=sent; }
record_delivery() { :; }
write_result() { :; }
''')
helper=d/'helper';raw(helper,(T/'notifier').read_text().replace('. /usr/libexec/unisoc-modem/sms-forward','. '+str(stub)))
env=dict(os.environ,FIXTURE=str(d),MU300_FORWARD_RUNTIME=str(d))
def send(i,**kw):
 request=dict(id=f'{i:032x}',slot=kw.pop('slot',0),radio_off=1,test=kw.pop('test',0))
 return json.loads(subprocess.run(['/bin/sh',str(helper)],input=json.dumps(request).encode(),env=dict(env,**kw),stdout=subprocess.PIPE,check=True,timeout=2).stdout)
assert send(1,test=1)['result']=='sent'
assert '本次不实际休眠' in (d/'sent').read_text()
assert send(1)['result']=='duplicate'
assert send(2,ENABLED='0')['result']=='disabled'
assert send(3,MODE='per_sim',slot=1)['profile']=='sim1'
print('PASS sender test, dedup, disabled, per_sim')
print('ALL HERMETIC DEVICE TESTS PASSED')
