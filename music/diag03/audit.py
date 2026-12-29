"""Final checks need only registration, active caches, locked model outputs and aggregate tables."""
from fit import *
from test_diag import leak
import xml.etree.ElementTree as ET

def main():
    leak()
    j=jobs()
    for f in ['fit-lock-v2','locked-predictions','score-lock','scored']:
        verify(read(OUT/(f+'.json')))
    train=set(j['order']['703'])
    assert all(set(ids)==train for ids in j['order'].values())
    details=rows(OUT/'split.csv')
    closed={r['id'] for r in details if r['partition']=='test' or r['format']=='SD'}
    files={r.stem for r in W.glob('*.npy')}
    assert files==set(read(OUT/'features.json')) and not files&closed
    assert len(files)==347 and len(set(r['group'] for r in details if r['partition']=='test'))==61
    scores=set()
    for z in schedule(j):
        r=read(RUN/(z['name']+'.json'))
        path=RUN/(z['name']+'.npz')
        assert r['job']==z and digest(path)==r['sha'] and r['free_min']>=3
        with np.load(path) as f:assert not set(f.files)&closed
        scored=read(OUT/'scores'/(z['name']+'.json'))['rows']
        for v in scored:
            key=tuple(v[k] for k in ('id','slot','part','leaves','size','seed'))
            assert key not in scores and v['id'] not in closed
            scores.add(key)
            assert v['runs']==sum(v[k] for k in ['passed','miss_candidate','miss_selection','inside','after'])
            assert v['ref']>=v['covered']>=v['hits'] and v['passed']<=v['oracle']<=v['runs']
    hist=read(OUT/'history/historical.json')
    assert (hist['exact'],hist['th_exact'],hist['passed'],hist['runs'])==(38,38,323,2422)
    tt=OUT/'tables'
    assert len(rows(tt/'by_seed.csv'))==216 and len(rows(tt/'learning.csv'))==72
    for q in rows(tt/'by_seed.csv'):
        if q['part']=='valid':assert int(q['charts'])==dict(all=126,**{'4':61,'5':61,'6':4})[q['slot']]
    assert len(ET.parse(OUT/'curve.svg').findall('.//{http://www.w3.org/2000/svg}circle'))==48
    results=hashes([*HERE.glob('*.py'),HERE/'protocol.md',*tt.glob('*.csv'),*OUT.glob('*.csv'),
                    *[p for p in OUT.glob('*.json') if p.name!='seal.json'],*list((OUT/'history').iterdir()),OUT/'curve.svg'])
    dump(OUT/'seal.json',results)
    verify(read(OUT/'seal.json'))
    print('checked',len(scores),'predicted charts across jobs;',len(results),'artifacts')
if __name__=='__main__':main()
