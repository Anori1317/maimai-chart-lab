"""Single-TAP Simai serializer. Times in milliseconds. No file or project dependencies."""
from functools import lru_cache
from bisect import bisect_right
from math import isfinite,ceil
from statistics import mean
from collections import Counter
import re
BEAT=96
BAR=BEAT*4
COMMON=(4,8,16,12,24,32,48)
FINE=(64,96,128,192,384)
EPS=1e-4
def require(test,why):
    if not test:raise ValueError(why)
def number(x):
    return not isinstance(x,bool) and isinstance(x,(int,float)) and isfinite(x)
def make_clock(clocks):
    """Map piecewise real tempo changes onto an exact musical tick axis."""
    out=[]
    for t,b in clocks:
        require(number(t) and number(b) and t>=0 and b>0,'bad clock')
        if not out:
            require(t==0,'clock must start at zero')
            tick=0
        else:
            start,prev,origin=out[-1]
            require(t>start,'unsorted BPM')
            step=60000/(prev*BEAT)
            delta=round((t-start)/step)
            require(delta>0 and abs(start+delta*step-t)<=EPS,'unrepresentable BPM boundary')
            tick=origin+delta
        out.append((t,b,tick))
    require(out,'missing clock')
    return out
def keys_for(times):
    return [(t,'72'[i%2]) for i,t in enumerate(times)]
def candidates(t,clock,stop,mode,limit):
    start,bpm,origin=clock
    step=60000/bpm/BEAT
    pos=origin+(t-start)/step
    nearest=round(pos)
    require(origin<=nearest<stop,'time falls outside speed section')
    err=abs(pos-nearest)*step
    if mode=='exact':
        require(err<=EPS,'off-grid time in exact mode')
        return [(nearest,0.)]
    if err<=EPS and any(nearest%(BAR//d)==0 for d in COMMON):return [(nearest,0.)]
    if mode=='fine':
        require(err<=limit+EPS,'rounding over limit')
        return [(nearest,err)]
    # Prefer simple values, with a penalty for moving an already playable subdivision.
    choices={}
    for i,d in enumerate(COMMON+FINE):
        stride=BAR//d
        q=round(pos/stride)*stride
        if not origin<=q<stop or q in choices:continue
        ms=abs(q-pos)*step
        if ms<=limit+EPS:
            cost=(0,.06,.13,.16,.35,.40,.53,1.45,1.55,1.60,1.75,2.0)[i]
            choices[q]=cost+.70*(ms/max(.01,limit))**2
    require(choices,'no eligible timing')
    return sorted(choices.items())
def snap(events,clocks,mode,limit,protected):
    require(mode in ('exact','fine','hand') and number(limit) and 0<=limit<=25,'mode/limit')
    starts=[x[0] for x in clocks];previous=-1
    history=[]
    # Monotone shortest path prevents collisions without deleting events or swapping buttons.
    for t,k in events:
        require(number(t) and t>=0 and t>previous,'strict time order')
        require(isinstance(k,str) and re.fullmatch('[1-8]',k),'only one key per TAP')
        previous=t
        j=max(0,bisect_right(starts,t+EPS)-1)
        stop=clocks[j+1][2] if j+1<len(starts) else float('inf')
        typ='exact' if any(a-EPS<=t<b-EPS for a,b in protected) else mode
        options=candidates(t,clocks[j],stop,typ,limit)
        now={}
        for tick,cost in options:
            if history:
                prev=min(((score,u) for u,(score,_) in history[-1].items() if u<tick),default=None)
                if prev is None:continue
                now[tick]=(prev[0]+cost,prev[1])
            else:now[tick]=(cost,None)
        require(now,'unresolvable collision at '+str(t))
        history.append(now)
    require(history,'empty chart')
    last=min(history[-1],key=lambda x:history[-1][x][0])
    result=[]
    for row in reversed(history):result.append(last);last=row[last][1]
    return list(reversed(result))
@lru_cache(maxsize=4096)
def gap(length):
    # Decompose off-grid waits into few notation changes. No stretch of empty 192nds.
    best=[(0,())]
    for n in range(1,length+1):
        opts=[]
        for d in COMMON+FINE:
            step=BAR//d
            for count in range(1,min(6,n//step)+1):
                cost,tail=best[n-count*step]
                opts.append((cost+count+4+.004*d,((d,count),)+tail))
        best.append(min(opts))
    return best[length][1]
def beat_options(keys,size):
    positions=sorted(keys)
    variants=[]
    for d in COMMON+FINE:
        step=BAR//d
        if size%step or any(i%step for i in positions):continue
        if size//step>12:continue
        cells=[keys.get(k,'')+',' for k in range(0,size,step)]
        if not re.search(',{9}', ''.join(cells)):variants.append(((d,''.join(cells)),))
    if not variants or variants[0][0][0]>48:
        spans=[];firsts=sorted({0,*positions})
        for a,b in zip(firsts,firsts[1:]+[size]):
            key=keys.get(a,'')
            for d,n in gap(b-a):
                token=key+','*n;key=''
                if spans and spans[-1][0]==d and spans[-1][1].count(',')+n<=8:
                    spans[-1]=(d,spans[-1][1]+token)
                else:spans.append((d,token))
        variants.append(tuple(spans))
    return variants
def bar_text(begin,end,taps):
    """Per-bar DP: fewer switches for repeated figures, isolated fine grids stay local."""
    states={None:(0,'')}
    for offset in range(begin,end,BEAT):
        stop=min(end,offset+BEAT)
        keys={j-offset:taps[j] for j in range(offset,stop) if j in taps}
        new={}
        for opt in beat_options(keys,stop-offset):
            for last,(score,raw) in states.items():
                s=raw+(' ' if raw else '');cost=score;prev=last
                for d,tok in opt:
                    if d!=prev:
                        cost+=3.3 if prev else 0
                        s+='{'+str(d)+'}';prev=d
                    cost+=tok.count(',')+(.015*d if d<=48 else 1.8)
                    s+=tok
                if prev not in new or new[prev][0]>cost:new[prev]=(cost,s)
        states=new
    text=min(states.values())[1]
    if text.startswith('{4}') and text.count('{')==1:text=text.replace(' ','')
    return text
def render(ticks,buttons,clocks):
    taps=dict(zip(ticks,buttons));rows=[];rest=0
    def flush():
        nonlocal rest
        while rest:
            take=min(rest,4);rows.append('{1}'+','*take);rest-=take
    for j,(start,bpm,origin) in enumerate(clocks):
        head='('+format(bpm,'.14g')+')'
        stop=clocks[j+1][2] if j+1<len(clocks) else max(origin+1,ticks[-1]+1)
        # Keep the true clock at every transition. Only the final tail can be padded.
        if j==len(clocks)-1:stop=origin+ceil((stop-origin)/BEAT)*BEAT
        for a in range(origin,stop,BAR):
            b=min(stop,a+BAR)
            if head:flush()
            if b-a==BAR and not any(t in taps for t in range(a,b)):
                if head:rows.append(head);head=''
                rest+=1;continue
            flush();rows.append(head+bar_text(a,b,taps));head=''
        flush()
    return '\n'.join(rows)+'\nE\n'
def export_slot(events,clocks,mode='hand',limit_ms=12.,protected=()):
    """Ordered (ms, key string), ordered (start_ms, BPM). Return body and audit data."""
    clock=make_clock(clocks);events=list(events)
    ticks=snap(events,clock,mode,limit_ms,protected)
    text=render(ticks,[k for _,k in events],clock)
    origins=[u for a,b,u in clock];output=[];errors=[]
    for tick,(old,k) in zip(ticks,events):
        a,b,u=clock[bisect_right(origins,tick)-1]
        ms=a+(tick-u)*60000/(BEAT*b)
        output.append((ms,k));errors.append(abs(ms-old))
    require(max(errors)<=limit_ms+EPS if mode!='exact' else max(errors)<=EPS,'timing limit')
    return text,dict(events=output,commas=text.count(','),moved=sum(x>EPS for x in errors),
        mean_ms=mean(errors),max_ms=max(errors),divisions=dict(Counter(re.findall(r'\{(\d+)\}',text))),
        longest_run=max(map(len,re.findall(',+',text))))
