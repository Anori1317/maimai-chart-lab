import sys,hashlib
from pathlib import Path
from fractions import Fraction
from collections import Counter,defaultdict
HERE4=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE4.parent/'t3'))
from score import sealed,rep
from run import JOB
from pool import *

OUT4=WORK.parent/'outputs/T4'
LOCK=WORK/'t4'
BP=[10,25,50,100,200,500,1000,0]
assert hashlib.sha256((HERE4/'protocol.md').read_bytes()).hexdigest()=='482de0283f703333885f2e6afba1800e1a82be90fc343ca288713a809c2f9465'

def threshold(scores,bp):
    m=len(scores)*bp//10000
    cut=float(np.sort(scores)[::-1][m]) if bp and len(scores) else 1.01
    return cut,m,int(sum(scores==cut))

def measure(data,cut):
    songs=defaultdict(list)
    hits=den=gaps=dirty=added=0
    for sid,t,b,s,p in data:
        add=s[p>cut]
        pred=merge(b,add)
        ix,h=assign(t,pred)
        hits+=int(h.sum())
        den+=len(t)+len(pred)
        added+=len(add)
        for i,j,ok,g in group_scores(t,pred,ix):
            songs[sid].append(int(ok))
            gaps+=g
            dirty+=int(g>0)
    macro=sum(Fraction(sum(v),len(v)) for v in songs.values())/len(songs)
    return dict(f1=Fraction(2*hits,den),macro=macro,gaps=gaps,dirty=dirty,added=added)

def select(rows,key):
    k=int(key[1])
    data=[]
    with np.load(JOB/key/'scores.npz') as f:
        for r in outer(rows,k)[1]:
            b,w,_=load(k,'B',r)
            p=f[r['tag']]
            assert len(p)==len(w) and np.isfinite(p).all() and np.all((p>=0)&(p<=1))
            data.append((r['id'],r['times'],b,w[:,2],p))
    scores=np.concatenate([a[-1] for a in data])
    base=measure(data,1.01)
    grid=[]
    for bp in BP:
        cut,m,ties=threshold(scores,bp)
        a=measure(data,cut)
        n=a['added']
        assert n==int(sum(scores>cut)) and 0<=m-n<=max(0,ties-1)
        flags=dict(f1_fail=int(a['f1']<base['f1']),gap_fail=int(a['gaps']>base['gaps']),
                   clean_fail=int(a['dirty']>base['dirty']))
        first=next((q for q,z in flags.items() if z),'safe')
        delta=a['macro']-base['macro']
        reason=('none' if not bp else 'empty' if not n else 'no_gain' if delta<=0
                else 'blocked' if first!='safe' else 'eligible')
        grid.append(dict(model=key[0],test=k,val=(k+1)%5,bp=bp,N=len(scores),budget=m,
            cut=cut,ties=ties,short=m-n,added=n,macro=str(a['macro']),delta=float(delta),
            f1=float(a['f1']),gap_added=a['gaps']-base['gaps'],dirty_new=a['dirty']-base['dirty'],
            **flags,first=first,reason=reason))
    best=max((v for v in grid if v['first']=='safe'),
             key=lambda v:(Fraction(v['macro']),-v['added'],v['cut']))
    assert best['reason'] in ('eligible','none')
    for a in grid:
        a['selected']=int(a is best)
    return dict(cut=best['cut'],bp=best['bp'],grid=grid)

def lock(rows):
    assert threshold(np.array([.9,.8,.8,.6,.5,.4,.3,.2,.1,.0]),1000)==(.8,1,2)
    assert threshold(np.ones(10),1000)==(1.,1,10)
    LOCK.mkdir()
    OUT4.mkdir()
    policies={m+str(k):select(rows,m+str(k)) for m in 'AB' for k in range(5)}
    grid=[a for p in policies.values() for a in p['grid']]
    save(OUT4/'validation.csv',grid)
    tab=[]
    for m in 'AB':
        for k in [*range(5),'all']:
            part=[a for a in grid if a['model']==m and a['bp'] and (k=='all' or a['test']==k)]
            line=dict(model=m,test=k,n=len(part))
            for q in ['f1_fail','gap_fail','clean_fail']:
                line[q]=sum(a[q] for a in part)
                line['first_'+q]=sum(a['first']==q for a in part)
            for q in ['empty','no_gain','blocked','eligible']:
                line[q]=sum(a['reason']==q for a in part)
            line['selected_bp']=policies[m+str(k)]['bp'] if k!='all' else ''
            tab.append(line)
    save(OUT4/'gates.csv',tab)
    dump(LOCK/'policies.json',policies)
    dump(LOCK/'seal.json',fingerprints(WORK.parent,[HERE4/'protocol.md',HERE4/'study.py',
         JOB/'seal.json',LOCK/'policies.json',OUT4/'validation.csv',OUT4/'gates.csv']))
    print('sealed',[(key,v['bp']) for key,v in policies.items()])

def score(rows):
    compare_hashes(WORK.parent,read(LOCK/'seal.json'))
    p=read(LOCK/'policies.json')
    assert set(p)=={m+str(k) for m in 'AB' for k in range(5)}
    counts,groups,options=defaultdict(Counter),[],[]
    for r in rows:
        k=FOLD[r['id']]
        b,w,_=load(k,'B',r)
        masks={}
        for m in 'AB':
            key=m+str(k)
            with np.load(JOB/key/'scores.npz') as f:
                masks[m]=f[r['tag']]>p[key]['cut']
        rep.record(r,b,[[],w[masks['A'],2],w[masks['B'],2]],counts,groups)
        options.extend(dict(id=r['id'],main_A=int(a),main_B=int(bv))
                       for a,bv in zip(masks['A'],masks['B'],strict=True))
    assert len(options)==15457
    folder=OUT4/'main'
    folder.mkdir()
    rep.summarize_grid(folder,counts,groups,p,options)
    dump(LOCK/'score.json',fingerprints(WORK.parent,[LOCK/'seal.json',*folder.glob('*')]))
    print(read(folder/'acceptance.json'))

if __name__=='__main__':
    rows,_=sealed()
    {'lock':lock,'score':score}[sys.argv[1]](rows)
