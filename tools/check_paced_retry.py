"""Run upstream's C packet-retry harness on the actually patched TX function.

Only the clock/delay helper is stubbed; packet/checksum/ownership code is real.
Requires the pinned upstream checkout and its host C compiler test harness.
"""
from pathlib import Path
import argparse,importlib.util,subprocess,sys,tempfile,unittest,shutil
from rootfs import PROJECT,apply_exact

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);a=p.parse_args()
 source=a.source.resolve()
 if not shutil.which('cc'):raise SystemExit('Host C compiler required; refusing a skipped packet-retry validation')
 subprocess.run([sys.executable,str(PROJECT/'tools/check_upstream.py'),'--source',str(source)],check=True)
 patch=(PROJECT/'patches/kernel/0001-sipa-eth-sa-tx-pacing.patch').read_text()
 eth=apply_exact((source/'upstream/modules/sprd_modem/sipa_v3/sipa_eth.c').read_bytes(),patch.split('diff --git ')[1]).decode()
 sys.path.insert(0,str(source/'tests'))
 spec=importlib.util.spec_from_file_location('paced_upstream_retry',source/'tests/test_sipa_tx_retry.py')
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 area=PROJECT/'.gpt/pacing-retry';area.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=area) as directory:
  module.TOP=Path(directory);f=module.TOP/'upstream/modules/sprd_modem/sipa_v3/sipa_eth.c';f.parent.mkdir(parents=True);f.write_text(eth)
  case=module.SipaRetry('test_busy_retains_packet_and_checksum_until_accepted');compile_run=case.run_c
  def execute(code):
   code=code.replace('typedef uint16_t __sum16;','typedef uint16_t __sum16;\ntypedef uint64_t u64;')
   code=code.replace('int state,nic_id;','int state,nic_id;\n    u64 pace_last_ns; unsigned int pace_prev_len;')
   code=code.replace('static netdev_tx_t sipa_eth_start_xmit(',
      'static u64 sipa_eth_pace_tx(struct sipa_eth *eth,unsigned int len) { return 123; }\nstatic netdev_tx_t sipa_eth_start_xmit(')
   code=code.replace('assert(frees==free_before && stats.tx_packets==0);',
      'assert(frees==free_before && stats.tx_packets==0); assert(eth.pace_last_ns==0 && eth.pace_prev_len==0);')
   code=code.replace('assert(stats.tx_packets==1 && stats.tx_bytes==original_len);',
      'assert(stats.tx_packets==1 && stats.tx_bytes==original_len); assert(eth.pace_last_ns==123 && eth.pace_prev_len==original_len+(raw?ETH_HLEN:0));')
   compile_run(code)
  case.run_c=execute
  result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([case]))
  if not result.wasSuccessful():raise SystemExit(1)
 print('PASS patched TX retry/checksum ownership and successful-handoff pacing accounting')

if __name__=='__main__':main()
