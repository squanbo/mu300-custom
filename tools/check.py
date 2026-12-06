"""Local/CI checks and a deliberately narrow public-source privacy guard."""
from pathlib import Path
import ast,json,re,subprocess,sys,shutil,hashlib
R=Path(__file__).resolve().parents[1]
errors=[];count=0
for p in R.rglob('*'):
 if not p.is_file() or any(x in ('.git','.gpt','__pycache__') for x in p.relative_to(R).parts):continue
 n=p.relative_to(R).as_posix();count+=1
 if p.suffix in ('.ko','.ota','.img','.zip'):errors.append('Generated binary in source: '+n);continue
 s=p.read_text(encoding='utf-8')
 for pattern,label in [
  (r'-----BEGIN (?:OPENSSH|RSA|EC|DSA) PRIVATE KEY-----','private key'),
  (r'\bgh[pousr]_[A-Za-z0-9]{20,}\b','GitHub token'),
  (r'github_pat_[A-Za-z0-9_]{30,}','GitHub token'),
  (r'\b\d{7,12}:[A-Za-z0-9_-]{30,}\b','bot token'),
  (r'[A-Za-z]:[\\/](?:Users|squanbo)[\\/]','local user path'),
 ]:
  if re.search(pattern,s):errors.append(label+': '+n)
 if p.suffix=='.py':ast.parse(s,filename=n)
 if p.suffix=='.json':json.loads(s)
 if p.suffix in ('.js','.cjs'):
  node=shutil.which('node')
  if node:subprocess.run([node,'--check',str(p)],check=True)
 if p.suffix=='.sh' or s.startswith('#!/bin/sh'):
  shell=shutil.which('bash' if p.suffix=='.sh' else 'sh')
  if shell:subprocess.run([shell,'-n',str(p)],check=True)
for n in ('patches/rootfs/manifest.json','project.json','reference/target.json','symlinks.json'):
 assert (R/n).is_file(),n
target=json.loads((R/'reference/target.json').read_text())
assert hashlib.sha256((R/'reference/kernel-6.18.54.config').read_bytes()).hexdigest()==target['config_sha256'],'Reference build config hash mismatch'
if errors:raise SystemExit('\n'.join(errors))
print(f'PASS: {count} public source files, Python/JSON/JS/shell syntax and privacy patterns')
