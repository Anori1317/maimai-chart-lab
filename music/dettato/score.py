"""Score only after all predictions have been sealed. Uses M8-1C timing rules."""
from worker import *
import csv
from collections import Counter
import numpy as np
sys.path.insert(0,str(HERE.parent/'m81b'))
from match import E,match

def evaluate(truth,times,offset):
    assert times==sorted(set(times))
    ref=[E(t,0) for t,g in truth]
    assert len(ref)==43
    h=match(ref,[E(t,0) for t in times])
    fp=[t-offset for i,t in enumerate(times) if i not in h.values()]
    def errors(a,b):return sum(a<=t<b for t in fp)
    runs=set()
    pairs=[]
    for j in range(0,40,5):
        if all(i in h for i in range(j,j+5)) and not errors(ref[j].t-offset-.025,ref[j+4].t-offset+.1):
            runs.add(j)
        if truth[j][1]<4:
            for i in range(j,j+4):
                d=ref[i+1].t-ref[i].t
                if d<.08:pairs.append((d,i in h and i+1 in h))
    return dict(n=len(times),hit=len(h),runs=len(runs),pairs=len(pairs),both=sum(b for _,b in pairs),
        fast=sum(d<.04 for d,_ in pairs),fast_hit=sum(b for d,b in pairs if d<.04),
        tail=errors(10.06,11),silent=errors(11,11.55),back=errors(9.25,10.06),
        accompaniment=sum(i in h for i in range(40,43))),runs

def score(out,case):
    assert verify()==read(out/'lock.json')
    sub=out/case
    for k,h in read(out/'sealed.json').items():assert digest(sub/k)==h
    pred=read(sub/'blind.json')['data']
    bp=read(INPUT/'bp-cpu/blind.json')
    assert digest(INPUT/'ref.json')==read(INPUT/'sha.json')['ref.json']
    truth=read(INPUT/'ref.json')
    assert len(pred)==24 and pred.keys()==bp.keys()==truth.keys()
    stages=['B1','B0','D0','D1','Dn','D2']
    stats={k:Counter() for k in stages}
    data=[]
    complete={}
    for key,q in sorted(pred.items()):
        assert len(bp[key][0])==len(bp[key][1])==len(q['D0'])
        with np.load(sub/(key+'.npz')) as f:
            for prefix,tag in [('base','D1'),('repair','D2')]:
                assert sorted(set(f[prefix+'_onset']))==q[tag]
                assert (f[prefix+'_offset']>f[prefix+'_onset']).all()
            for name in ('onset','frame','offset','onset2','frame2','offset2'):
                assert np.isfinite(f[name]).all() and f[name].shape==(600,88)
        for tag,times in zip(stages,[*bp[key],*[q[k] for k in stages[2:]]],strict=True):
            v,runs=evaluate(truth[key],times,.41*int(key[-1]))
            complete[key,tag]=runs
            stats[tag].update(v)
            data.append(dict(key=key,bpm=[120,150,180,200,220,250][int(key[:2])//2],model=tag,**v))
    for m,v in stats.items():
        h=v['hit']
        v.update(dict(precision=h/v['n'],recall=h/1032,f1=2*h/(1032+v['n'])))
        print(m,v['n'],h,round(v['f1'],4),v['runs'],v['both'],v['fast_hit'],v['tail'],v['silent'],v['accompaniment'])
    assert (stats['B1']['runs'],stats['B0']['runs'],stats['B0']['both'])==(21,71,45)
    pairs={}
    for x,y in [('B0','D0'),('D1','D2'),('D1','Dn')]:
        gain=Counter()
        up=down=0
        for key in pred:
            a,b=complete[key,x],complete[key,y]
            gain[key[:2]]+=len(b)-len(a)
            up+=len(b-a)
            down+=len(a-b)
        v,w=stats[x],stats[y]
        wins=sum(z>0 for z in gain.values())
        passed=up>down and wins>=7 and w['both']>=v['both'] and w['silent']<=v['silent'] and w['tail']<=v['tail']
        pairs[x+'->'+y]=dict(gain=up,loss=down,delta=gain,wins=wins,passed=passed)
    with (out/'per_file.csv').open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
    resources={k:sum(a[k] for a in pred.values()) for k in ('stage1','stage2','transcribed','kept','inserted','dropped')}
    print(pairs,resources)
    save(out/'summary.json',dict(stats=stats,pairs=pairs,resources=resources))

if __name__=='__main__':
    score(Path(sys.argv[1]),sys.argv[2])
