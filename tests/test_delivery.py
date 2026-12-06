"""Apply/rollback real OTA transactions in a temporary root; never on hardware."""
from pathlib import Path
import json,os,subprocess,sys,tempfile,unittest
R=Path(__file__).resolve().parents[1]
U=Path(os.environ.get('MU300_TEST_UPSTREAM',str(R/'.gpt/validation-upstream')))

@unittest.skipUnless(sys.platform=='linux' and os.geteuid()==0 and (U/'installer/tests/test_ota.py').is_file(),'Linux root and pinned upstream installer fixture required')
class Delivery(unittest.TestCase):
 def test_upgrade_and_rollback_preserve_power_buttons_sa_and_user_data(self):
  sys.path[:0]=[str(U/'installer'),str(U/'installer/tests')]
  from test_ota import mu_release
  from backend.ota_package import analyze
  from backend.ota_engine import Engine,Patch
  area=R/'.gpt/delivery-tests';area.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=area) as directory:
   root=Path(directory);live=root/'live';live.mkdir()
   saved={'etc/mu300/button-actions.json':b'{"wifi_short":"none","double_ms":700}',
          'etc/mu300/power-idle.json':b'{"enabled":true,"battery_minutes":30}',
          'etc/mu300/sa-pacing.json':b'{"enabled":true,"restore_on_boot":true}',
          'etc/config/unisoc_modem':b"config modem 'main'\n option data_sim '0'\n",'root/user-data':b'KEEP USER DATA'}
   code={n:(R/'.gpt/upstream-check/rootfs'/n).read_bytes() for n in ('opt/mu300/bin/mu300-sysd','usr/libexec/unisoc-modem/buttons.py','usr/lib/mu300-power/mu300_power.py','www/luci-static/resources/mu300/buttons.js')}
   old={n:b'old-system-file' for n in code}
   old.update({'lib/modules/6.18.54/sipa-core.ko':b'old-core','lib/modules/6.18.54/sipa_eth.ko':b'old-eth'})
   code.update({'lib/modules/6.18.54/sipa-core.ko':b'new-core-fixture','lib/modules/6.18.54/sipa_eth.ko':b'new-eth-fixture'})
   for n,data in {**old,**saved}.items():
    p=live/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
   identity=live/'etc/mu300/release.json';identity.write_text(json.dumps(dict(image_version='mu300-test-1',profile='mu300',kernel_release='6.18.54')))
   for version,files in ((1,old),(2,code)):
    path=root/str(version);mu_release(path,'mu300-test-'+str(version),files)
    p=path/'desktop/release.json';m=json.loads(p.read_text());m['kernel_release']='6.18.54';p.write_text(json.dumps(m))
   package=root/'update.ota';result=analyze(root/'1',root/'2',package)
   self.assertTrue(result['can_export'],result['blockers'])
   with Patch(package) as patch:self.assertEqual(Engine(live).apply(patch)['status'],'complete')
   for n,data in saved.items():self.assertEqual((live/n).read_bytes(),data)
   for n,data in code.items():self.assertEqual((live/n).read_bytes(),data)
   engine=U/'installer/runtime/luci-app-unisoc-ota/root/usr/lib/unisoc-ota/engine.py'
   result=subprocess.run([sys.executable,str(engine),'rollback','--root',str(live)],capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stdout+result.stderr)
   for n,data in old.items():self.assertEqual((live/n).read_bytes(),data)
   for n,data in saved.items():self.assertEqual((live/n).read_bytes(),data)
