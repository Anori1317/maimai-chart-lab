"""Diagnostics for the pre-registered 25 ms operating point."""
from collections import Counter,defaultdict
import numpy as np
from match import E,match


def ratio(a,b):
    return a/b if b else None


def bucket(x):
    return "lt40" if x<.04-1e-8 else "40-80" if x<.08-1e-8 else "80-125" if x<.125-1e-8 else "ge125"


def coarse(s):
    if s in {"bass","keys","synth","drums"}:
        return s
    if "Bass" in s:
        return "bass"
    if "Piano" in s:
        return "keys"
    if "Synth" in s:
        return "synth"
    return "other"


def kind(e,ref,remaining=None):
    if any(x.p==e.p and abs(x.t-e.t)<=.025000001 for x in ref):
        return "duplicate"
    if any(x.p==e.p and x.t<e.t<x.end for x in ref):
        return "split"
    if any(e.p-x.p in (12,19,24,28,31,34) and x.t-.025<=e.t<=x.end+.025 for x in ref):
        return "harmonic_like"
    if 23.43<=e.t<24.4:
        return "decay"
    return "other"


def extra(r,b1,b2):
    # Retain only identical attack keys, no proximity-based substitution.
    lookup=defaultdict(list)
    for j,e in enumerate(b2):
        lookup[e.t,e.p].append(j)
    carry={}
    for i,e in enumerate(b1):
        if lookup[e.t,e.p]:
            carry[i]=lookup[e.t,e.p].pop()
    baseline=match(r,b1)
    fixed={i:carry[j] for i,j in baseline.items() if j in carry}
    added=sorted(j for v in lookup.values() for j in v)
    left=[i for i in range(len(r)) if i not in fixed]
    hits=match([r[i] for i in left],[b2[j] for j in added])
    valid={added[j]:left[i] for i,j in hits.items()}
    a=[(j,"valid" if j in valid else kind(b2[j],r)) for j in added]
    return a,len(b1)-len(carry),len(baseline)-len(fixed)


def detail(name,r,labels,p,h,stats,tag,out,confusion):
    def put(metric,n=1,d=1):
        stats[metric][0]+=int(n)
        stats[metric][1]+=int(d)
    def sub(group,n,d=1):
        stats[group][0]+=n
        stats[group][1]+=d
    groups=defaultdict(list)
    lines=defaultdict(list)
    chords=defaultdict(list)
    seen=set(h.values())
    switches=[]
    def hit(i):
        return i in h
    def both(i,j):
        return hit(i) and hit(j) and p[h[i]].t<p[h[j]].t
    for i,(e,lab) in enumerate(zip(r,labels)):
        g=lab["g"]
        groups[g].append(i)
        chords[e.t].append(i)
        lines[lab["line"]].append(i)
        if g=="switch":
            switches.append(i)
        for group in ["group/"+g,"voice/"+e.src,"line/"+lab["line"],
                      "level/"+("weak" if lab["gain"]<.1 else "strong")]:
            put(group,hit(i))
        if lab["div"]:
            put("division/"+str(lab["div"]),hit(i))
        if lab["line"] in ("lead","second"):
            put("foreground",hit(i))
        for axis,step in [("bp",36164/22050),("ym",32767/16000)]:
            j=round(e.t/step)
            edge=0<j<26/step and abs(e.t-j*step)<=.1
            put(axis+("/edge" if edge else "/inside"),hit(i))
            if int(e.t/step)!=int(e.end/step):
                put(axis+"/spanning",hit(i))
                if hit(i) and p[h[i]].end is not None:
                    put(axis+"/early_end",p[h[i]].end<e.end-max(.05,.2*(e.end-e.t)))
        if name in ("Y0","S0","S1","S2"):
            dest=p[h[i]].src if hit(i) else "miss"
            confusion[name,e.src,dest]+=1
            if name.startswith("S") and hit(i):
                expected="bass" if e.src=="bass" else "other"
                put("stem/"+expected,expected in dest.split("+"))
                put("unique_stem/"+expected,expected==dest)
        if hit(i):
            v=p[h[i]]
            out.append(dict(**tag,index=i,section=g,t=e.t,p=e.p,end=e.end,pt=v.t,pend=v.end,
                            source=v.src,error_ms=1000*(v.t-e.t),
                            offset_ms=1000*(v.end-e.end) if v.end is not None else None))
            if v.end is not None:
                put("offset_ok",abs(v.end-e.end)<=max(.05,.2*(e.end-e.t)))
    for seq in lines.values():
        for i,j in zip(seq,seq[1:]):
            a,b=r[i],r[j]
            delta=b.t-a.t
            if delta<=0:
                continue
            z=bucket(delta)
            put("ioi/"+z,hit(j))
            put("pair/"+z,both(i,j))
            if both(i,j):
                err=abs((p[h[j]].t-p[h[i]].t)-delta)*1000
                sub("interval_mae_ms",err)
                sub("interval_ms/"+z,err)
            if a.p==b.p:
                put("same_pitch_all",both(i,j))
                if a.end>b.t:
                    put("overlap",both(i,j))
                if hit(i) and p[h[i]].end is not None:
                    put("merge_proxy",not hit(j) and p[h[i]].end>b.t)
            if labels[i]["g"]==labels[j]["g"] and labels[i]["g"].startswith("repeat"):
                put("retrigger",both(i,j))
                put("retrigger/"+z,both(i,j))
            if labels[i]["g"]==labels[j]["g"] and labels[i]["g"].startswith("alt"):
                put("alternate",both(i,j))
    for i,j in zip(switches,switches[1:]):
        if labels[i]["line"]!=labels[j]["line"]:
            put("switch_both",both(i,j))
            if both(i,j):
                sub("switch_boundary_mae_ms",abs(p[h[j]].t-r[j].t)*1000)
            if name=="Y0":
                put("switch_class",both(i,j) and all(coarse(p[h[k]].src)==r[k].src for k in (i,j)))
    for g,ii in groups.items():
        if g.startswith(("repeat","alt")) or g in ("up","down","arp"):
            ok=all(both(i,j) for i,j in zip(ii,ii[1:]))
            put("runs",ok)
            put("runs/"+g,ok)
            related={r[i].p for i in ii}
            clean=not any(j not in seen and v.p in related and r[ii[0]].t-.025<=v.t<=r[ii[-1]].t+.025
                          for j,v in enumerate(p))
            put("runs_clean",ok and clean)
    for ii in chords.values():
        if len(ii)>1:
            put("poly",all(hit(i) for i in ii))
            put("poly_tones",sum(hit(i) for i in ii),len(ii))
            if labels[ii[0]]["g"]=="chord":
                put("triad",all(hit(i) for i in ii))
    fp=Counter(kind(e,r) for j,e in enumerate(p) if j not in seen)
    for key in ["duplicate","split","harmonic_like","decay","other"]:
        put("fp/"+key,fp[key],len(p)-len(h))


def quiet(p,matched,stats):
    seen=set(matched.values())
    for label,t,u in [("silent",24.4,26),("tail",23.43,24.4),("accompanied",17.84,18.60)]:
        n=sum(t<=e.t<u and j not in seen for j,e in enumerate(p))
        stats[label+"_fp_s"][0]+=n
        stats[label+"_fp_s"][1]+=u-t
