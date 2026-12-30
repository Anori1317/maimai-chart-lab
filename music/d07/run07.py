from pathlib import Path
import sys
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H.parent/'d06'))
from propose import ROOT,O6,W6,read,rows,verify,hashes,dump,guard,a,inputs,np,frames,table,d
import score06 as s
O=ROOT/'outputs/D07'
W=ROOT/'work/D07'

def veto(x,y,z):
    return x is not None and abs(z-y-(y-x))<=1

def check():
    inputs()
    for name in ['seal','prediction-lock','oof-lock','valid-lock']:
        verify(read(O6/(name+'.json')))
    dump(O/'plan.json',hashes([H/'protocol.md',H/'run07.py',O6/'seal.json']))

def stage(part):
    check()
    if part=='valid':verify(read(O/'oof-lock.json'))
    pack=read(W6/(part+'.json'))
    ev=[q for q in pack['events'] if q['reason']=='accept']
    for tag,group in s.t5.by(ev,'job'):
        with np.load(a.RUN/(tag['job']+'.npz')) as aa:
            for meta,items in s.t5.by(group,'id'):
                p=aa[meta['id']]
                anchors=frames(p)[p[:,1]>=items[0]['ta']].tolist()
                for q in items:
                    i=anchors.index(q['left'])
                    guard(i>=1 and anchors[i-1:i+3]==[q[k] for k in ['prev','left','right','next']],'anchors')
                    x=anchors[i-2] if i>=2 else None
                    q.update(x=x,veto=veto(x,q['prev'],q['left']))
    guard(len(ev)==dict(oof=701,valid=193)[part] and all('veto' in q for q in ev),'coverage')
    dest=W/(part+'.json')
    dump(dest,dict(charts=pack['charts'],events=ev))
    dump(O/(part+'-lock.json'),hashes([dest,O/'plan.json']))
    print(part,'J',len(ev),'veto',sum(q['veto'] for q in ev),'P',sum(not q['veto'] for q in ev))

def adapter(path):
    data=read(path)
    # D06 scorer accepts a nested pair. Internal U maps to original J, internal J to P.
    if path.parent==W:
        for e in data['events']:
            if e['veto']:e['reason']='no_B'
    return data

def compare(changes):
    result=[]
    cols='part seed id slot first last'.split()
    pairs={}
    for q in changes:
        k=tuple(q[x] for x in cols)
        guard(q['arm'] not in pairs.setdefault(k,{}),'duplicate')
        pairs[k][q['arm']]=q
    for k,b in pairs.items():
        j,p=(b.get(arm,{}) for arm in ['J','P'])
        m,n=j.get('delta',0),p.get('delta',0)
        result.append(dict(**dict(zip(cols,k)),J=m,P=n,saved=int(m<0 and n>=0),lost=int(m>0 and n<=0),
                           new_break=int(m>=0 and n<0),new_fix=int(m<=0 and n>0),
                           J_gap=j.get('gap_loss',0),P_gap=p.get('gap_loss',0)))
    return result

def score():
    check()
    for name in ['oof','valid']:verify(read(O/(name+'-lock.json')))
    verify(read(d.O/'scored.json'))
    s.FEATURES=read(a.OUT/'features.json')
    s.W6=W
    s.read=adapter
    data=[];changes=[];detail=[]
    for part in ['oof','valid']:
        aa,cc,dd,_=s.score(part)
        data.extend(aa);changes.extend(cc);detail.extend(dd)
    per,overall,ci,songs,gate=s.summarize(data)
    for arr in [data,changes,detail,per,overall]:
        for q in arr:
            q['arm']={'A':'A','U':'J','J':'P'}[q['arm']]
            if q.get('reason')=='no_B':q['reason']='vetoed_in_P'
    for q in ci+songs:
        q['contrast']=q['contrast'].replace('J','P').replace('U','J')
    guard(gate['primary']['contrast']=='P-A','primary')
    key=lambda r:tuple(str(r[u]) for u in ['part','id','slot','seed','arm'])
    old={key(r):r for r in rows(O6/'tables/by_chart.csv')}
    for q in data:
        if q['arm']!='P':
            guard(all(str(v)==old[key(q)][k] or (v is None and not old[key(q)][k]) for k,v in q.items()),'D06 reference')
    out=O/'tables';out.mkdir()
    for name,rr in dict(by_chart=data,by_seed=per,overall=overall,paired=ci,by_group=songs,
                         changes=changes,additions=detail,comparison=compare(changes)).items():
        table(out/(name+'.csv'),rr)
    dump(O/'gate.json',gate)
    print(gate)
if __name__=='__main__':
    arg=sys.argv[1]
    if arg in ['oof','valid']:stage(arg)
    elif arg=='score':score()
    else:raise ValueError(arg)
