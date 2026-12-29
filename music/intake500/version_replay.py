"""Reopen accepted stages with unchanged original intake.quality and compare against source."""
from version_qc import *

def replay(s,pl):
    r=lib.read(QC/(s+'.json'))
    if not r['pass_qc']:return r['reason']
    verify_one(r)
    item=pl['items'][s]
    raw=read_pair(item,pl['packages'][item['archive']])
    guard(all(raw[k]==(DATA/s/k).read_bytes() for k in PAIR),'source')
    m,v=quality(item['ref'],raw)
    guard(m==r['measure'] and np.array_equal(v,np.load(DATA/s/'feature.npy',allow_pickle=False)),'replay')
    return 'match'
if __name__=='__main__':
    pl=validate()
    result={}
    for _,ids in pl['batches']:
        with ThreadPoolExecutor(max_workers=3) as pool:
            result.update(zip(ids,pool.map(lambda s:replay(s,pl),ids)))
        print(Counter(result.values()),flush=True)
    values=dict(results=result,script=lib.sha(Path(__file__)),hashes={s:lib.sha(QC/(s+'.json')) for s in result})
    f=OUT/'replayed.json'
    if f.exists():guard(lib.read(f)==values,'changed')
    else:lib.write(f,values)
