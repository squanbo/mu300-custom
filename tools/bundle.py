"""Build a source overlay bundle; this ZIP is not directly flashable."""
from pathlib import Path
import hashlib,json,zipfile
R=Path(__file__).resolve().parents[1]
version=json.loads((R/'project.json').read_text())['version'];out=R/'.gpt/dist';out.mkdir(parents=True,exist_ok=True)
p=out/f'mu300-custom-{version}-source.zip'
with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED) as z:
 for f in sorted(R.rglob('*')):
  if f.is_file() and not any(n in ('.git','.gpt','__pycache__') for n in f.relative_to(R).parts):z.write(f,f.relative_to(R))
(out/(p.name+'.sha256')).write_text(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n')
print(p)
