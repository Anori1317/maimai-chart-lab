"""Run production scoring without any chart answers."""
from prepare16 import *
from rhythm import estimate,segment
from collections import Counter
import hashlib
sys.path.insert(0,str(M/'d13'))
from predict13 import time_shift

def audio(x):
    a=x['start']-4
    raw=d.mono(R/x['path'])[a*16000:(a+20)*16000]
    check(hashlib.sha256(raw.tobytes()).hexdigest()==read(W/(x['id']+'.json'))['input_sha'],'audio origin')
    return raw

def produce(x):
    i=x['id'];raw=audio(x)
    drum=np.load(W/(i+'-stems.npy'))[:2000,0]
    events=d.mix(raw)+d.trans(drum[:,4],np.expm1(drum[:,6])/100,'D')
    notes=[]
    with np.load(W/(i+'.npz')) as u:
        events+=d.pitch(u['onset'],1)+d.pitch(u['onset2'],2)
        for l,h,k,s,c in zip(*(u['on_'+n] for n in ['onset','offset','pitch','slot','conf'])):
            if h>4 and l<16 and h-l>=.4-1e-9:
                notes.append(dict(begin=float(l-2),end=float(h-2),key=int(k),lane=int(s),score=float(c)))
    clusters=d.merge(events)
    initial=[];evidence=[]
    for n,group in enumerate(clusters):
        e=group[0]['f']
        initial.append(dict(ms=e*10,lead=''.join(sorted({q['src'] for q in group if q['f']==e})),
                     src=''.join(sorted({q['src'] for q in group})),button=n%8+1,count=len(group)))
        evidence.extend(dict(index=n,**u) for u in group)
    time_shift(initial)
    clock=estimate([q for q in events if 0<=q['f']<1200],x['bpm'])
    rhythm,phrases=segment([q['T'] for q in initial],clock)
    for q,z in zip(initial,rhythm):
        check(q['T']==z['A'],'baseline')
        q.update(z)
    for z in phrases:
        z.update(first_ms=initial[z['first']]['Q'],last_ms=initial[z['last']]['Q'])
    return dict(points=initial,long=notes,phrases=phrases,clock=clock,evidence=evidence)

def report(x,result):
    p=result['points'];clock=result['clock']
    delta=np.array([q['delta'] for q in p])
    reasons=Counter(z['reason'] for z in p)
    grids=Counter(z['grid'] for z in p if z['reason'] in ['already','moved'])
    return dict(id=x['id'],title=x['title'],bpm=x['bpm'],start=x['start'],n=len(p),first_stage=sum(q['move'] for q in p),
            phase=round(clock['phase'],2),margin=round(clock['margin'],3),contrast=round(clock['contrast'],3),
            weak=sum(b['weak'] for b in clock['blocks']),long=len(result['long']),phrases=len(result['phrases']),
            **{f'g{k}':grids[k] for k in (8,12,16,24,32)},
            **{k:reasons[k] for k in ('moved','already','phase'+'_guard','swing','offgrid','isolated','outlier','boundary','collision') if k!='phase_guard'},
            cautious=reasons['phase'],earlier=int(sum(delta<0)),later=int(sum(delta>0)),
            median_all=float(np.median(abs(delta))),mean_all=round(float(abs(delta).mean()),3),
            max_abs=int(max(abs(delta))),min_Q=int(min(np.diff([q['Q'] for q in p]))))
def run():
    verify(read(O/'rhythm-lock.json'));verify(read(O/'cache-lock.json'))
    rows=[];changes=[];files=[O/'cache-lock.json',O/'rhythm-lock.json',O/'fixtures.json']
    (O/'evidence').mkdir(exist_ok=True)
    for x in plan():
        r=produce(x);s=report(x,r)
        print(s['id'],s['n'],s['phase'],s['margin'],s['weak'],s['moved'],s['max_abs'],s['min_Q'])
        f=O/'evidence'/(x['id']+'.json')
        write(f,r);files.append(f);rows.append(s)
        changes.extend(dict(id=x['id'],index=j+1,original_A=x['start']*1000+p['A'],
                    original_Q=x['start']*1000+p['Q'],**p) for j,p in enumerate(r['points']))
    write(O/'summary.json',rows)
    files.append(O/'summary.json')
    for name,data in [('summary',rows),('points',changes)]:
        f=O/(name+'.csv')
        if not f.exists():table(f,data)
        files.append(f)
    write(O/'events-lock.json',lock(files))
if __name__=='__main__':run()
