"""Hash all outputs, recheck frozen inputs and confirm coverage."""
from study import *
def main():
    items=plan()
    for name in ['infer-lock','prediction-lock','cached']:
        verify(read(O/(name+'.json')))
    receipts=[read(W/(x['id']+'.json')) for x in items]
    stats=[read(p) for p in O.glob('resource-*.json')]
    check(len(receipts)==24 and all(z['code']==read(O/'infer-lock.json') for z in receipts),'receipts')
    names=[x for s in stats for x in s['processed']]
    check(sorted(names)==sorted(x['id'] for x in items),'resources')
    summary=dict(n=len(names),peak=max(v['peak'] for v in stats),min_free=min(v['min_free'] for v in stats),
        load=sum(v['load_s'] for v in stats),total=sum(v['total_s'] for v in stats),
        wall=sum(v['wall_s'] for v in receipts),network=sum(v['network_s'] for v in receipts),
        cache_bytes=sum(f.stat().st_size for f in W.glob('*.npz')))
    write(O/'resources.json',summary)
    files=[*H8.glob('*.py'),H8/'protocol.md',H8/'README.md',M/'D08.md',
            M/'d05/measure.py',M/'diag03/metrics.py',M/'groups.py',
            *(O/'tables').glob('*.csv'),*(O/'diagnostics').glob('*.csv'),*(p for p in O.glob('*.json') if p.name!='seal.json')]
    write(O/'seal.json',lock(files))
    verify(read(O/'seal.json'))
    print('verified',len(files),summary)
if __name__=='__main__':main()
