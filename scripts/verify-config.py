"""Reject kernel option drift except build-tool version strings."""
import difflib
import re
import sys
from pathlib import Path

allowed = re.compile(r'^CONFIG_(CC_VERSION_TEXT|GCC_VERSION|AS_VERSION|LD_VERSION|PAHOLE_VERSION)=')

def options(filename):
    return sorted(line for line in Path(filename).read_text().splitlines()
                  if (line.startswith('CONFIG_') or re.fullmatch(r'# CONFIG_\w+ is not set', line))
                  and not allowed.match(line))

before, after = map(options, sys.argv[1:3])
if before != after:
    print('\n'.join(difflib.unified_diff(before, after, fromfile='reference', tofile='build')))
    raise SystemExit('Kernel configuration drift: refusing to produce a module')
print('Kernel options match reference (tool version strings may differ).')
