"""OOF-only D08 ranking. All times are integer 10 ms A frames unless marked."""
from study import *
import numpy as np

def strongest(on,f):
    # f is measured from the 20s input start. Raw Dettato frames are 20 ms.
    choices=[]
    for j in range(f//2-1,f//2+3):
        if abs(2*j-f)>2:continue
        check(0<j<len(on)-1,'context')
        idx=np.flatnonzero((on[j]>on[j-1])&(on[j]>=on[j+1]))
        if len(idx):
            k=int(idx[on[j,idx].argmax()])
            choices.append((-float(on[j,k]),j,k))
    if not choices:return None
    v,j,k=min(choices)
    return -v,j,k

def decoded(cache,tag,t):
    mask=np.abs(cache[tag+'_onset']-t)<=.025000000001
    return set(zip(cache[tag+'_slot'][mask].tolist(),cache[tag+'_pitch'][mask].tolist(),
                   cache[tag+'_onset'][mask].tolist()))

def evidence(x,maps):
    on=np.column_stack([maps['onset'],maps['onset2']])
    sustain=np.column_stack([maps['frame'],maps['frame2']])
    shift=(x['start']-4)*100
    out=[]
    for q in x['events']:
        f=q['frame']-shift
        left,mid,right=[strongest(on,q[k]-shift) for k in ['left','frame','right']]
        keys=[(p[2]%88+21 if p else None) for p in (left,mid,right)]
        o=c=s=0.
        if mid:
            o,j,k=mid
            s=float(sustain[j-3:j,k].mean())
            if left and right:
                a,b,d=keys
                c=2**(-(abs(a-b)+abs(d-b))/12)
        off=decoded(maps,'off',f/100)
        default=decoded(maps,'on',f/100)
        r=((q['score']-q['ta'])+(q['bscore']-q['tb']))/2
        out.append(dict(**q,start=x['start'],left_key=keys[0],key=keys[1],right_key=keys[2],
                  peak_frame=j*2+shift if mid else None,lane=k//88+1 if mid else None,
                  O=o,C=c,S=s,R=r,T=r+.15*(o*(1+c)-s),off=len(off),on=len(default),
                  suppressed=len(off-default),on_only=len(default-off)))
    return out

def decide(events):
    for _,rr in by(events,'id slot seed'):
        k=len(rr)//2
        check(len({q['frame'] for q in rr})==len(rr),'duplicate')
        for arm in ['R','T']:
            for i,q in enumerate(sorted(rr,key=lambda z:(-z[arm],z['frame']))):
                q['K']=k
                q['pick_'+arm]=int(i<k)
    return events

def predict(items):
    events=[]
    for x in items:
        path=W/(x['id']+'.npz')
        check(sha(path)==read(path.with_suffix('.json'))['sha'],'map cache')
        with np.load(path,allow_pickle=False) as a:
            events.extend(evidence(x,{k:a[k] for k in a.files}))
    return decide(events)

def main():
    items=plan()
    verify(read(O/'infer-lock.json'));verify(read(O/'cached.json'))
    events=predict(items)
    for arm in ['R','T']:
        check(sum(q['pick_'+arm] for q in events)==sum(x['budget'] for x in items),'budget')
    files=[O/n for n in ['plan.json','infer-lock.json','cached.json']]+[Path(__file__)]
    write(W/'ranking.json',events)
    write(O/'prediction-lock.json',lock(files+[W/'ranking.json']))
    print('rows',len(events),'K',sum(q['pick_R'] for q in events),'changed groups',
          len({q['group'] for q in events if q['pick_R']!=q['pick_T']}))
if __name__=='__main__':main()
