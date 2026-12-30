import sys,json
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from corpus import cases,digest
import numpy as np
root,cache=map(Path,sys.argv[2:])
rows=cases(cache)
manifest=json.loads((cache/'sources.json').read_text(encoding='utf8'))
assert len(manifest)==34
sizes={}
for r in rows:
    i=r['id']
    if i not in sizes:
        assert manifest[digest(root/r['folder']/'track.mp3')]==i
        for t in ('base','dsh','muq','stems'):
            x=np.load(cache/f'{i}-{t}.npy', mmap_mode='r')
            assert x.shape[1:]==dict(base=(16,),dsh=(3,),muq=(3,1024),stems=(4,7))[t] and x.size and np.isfinite(x).all()
            if t=='base': sizes[i]=len(x)
    assert 0<=min(r['times']) and max(r['times']) < sizes[i]/100
print('sources',len(sizes),'hours (10ms frames)',sum(sizes.values())/360000,'times',sum(len(r['times']) for r in rows),'all matched, finite')
