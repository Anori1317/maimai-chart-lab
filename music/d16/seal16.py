"""Seal the offline MiaCode delivery once. Does not modify any chart."""
from prepare16 import *
import re
files=[M/'D16.md',O/'MiaCode/验收说明.md',O/'verification.json',H/'read16.mjs',H/'README.md',H/'test16.py',H/'resume16.py',Path(__file__)]
for n in ['engine-lock','infer-lock','cached','cache-lock','rhythm-lock','events-lock','chart-lock','pair-lock']:
    path=O/(n+'.json')
    verify(read(path));files.append(path)
files.extend(O.glob('resource-*.json'))
for f in [M/'D16.md',H/'README.md',O/'MiaCode/验收说明.md']:
    for link in re.findall(r'\]\(([^)]+)\)',f.read_text(encoding='utf-8-sig')):
        check((f.parent/link).exists(),'link '+link)
write(O/'delivery-lock.json',lock(files))
print('locked',len(files))
