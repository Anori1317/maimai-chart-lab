"""Recreate proposals and scoring after seal, without loading model weights."""
from summary import *
from blind import propose
import io

def main():
    verify(read(O/'results-lock.json'))
    verify(read(O/'prediction-lock.json'))
    verify(read(O/'cached.json'))
    verify(read(O/'infer-lock.json'))
    pp=read(W/'proposals.json')
    for x in plan():
        sid=x['id'];p=W/(sid+'.npz')
        check(sha(p)==read(p.with_suffix('.json'))['sha'],'npz')
        with np.load(p,allow_pickle=False) as cache:
            check(cache['hidden'].shape[:2]==(1000,88),'hidden')
            for key in x['slots']:
                check(pp[sid+'-'+key]==propose(x,key,cache),'proposal drift')
    results=score()
    validate(*results)
    charts,points,runrows,examples,windows=results
    data=dict(charts=charts,points=points,runs=runrows,examples=examples,windows=windows,methods=combine(charts),bands=strata(points))
    for name,rr in data.items():
        with io.StringIO(newline='') as handle:
            w=csv.DictWriter(handle,list(dict.fromkeys(k for r in rr for k in r)))
            w.writeheader();w.writerows(rr)
            check(handle.getvalue().encode('utf-8-sig')==(O/'tables'/(name+'.csv')).read_bytes(),name)
    check(resources()==read(O/'resources.json'),'resource drift')
    print('recheck OK',len(pp),'charts',len(data),'tables')
if __name__=='__main__':main()
