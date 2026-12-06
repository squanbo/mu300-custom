import hashlib
import json
import sys
from pathlib import Path

project = Path(__file__).resolve().parent.parent
manifest = json.loads((project / 'reference/target.json').read_text())
source = Path(sys.argv[1])
for relative, expected in manifest['source_files_sha256'].items():
    actual = hashlib.sha256((source / relative).read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f'Unexpected base source: {relative}: {actual} != {expected}')
print('Base driver source hashes match pinned patch target.')
