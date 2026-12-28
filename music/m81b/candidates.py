"""Blind candidate generation only. No reference or event times are read."""
import json
from pathlib import Path
import numpy as np
from match import E,merge


def read(p):
    return json.loads(Path(p).read_bytes())


def local(x):
    return np.nonzero((x[1:-1]>x[:-2]) & (x[1:-1]>x[2:]) & (x[1:-1]>0))


def envelope(x,hop):
    scale=np.percentile(x,99,axis=0)
    a=np.max(x/np.where(scale>0,scale,np.inf),axis=1)
    return [(int(i),E(float(i*hop),0,score=float(a[i]))) for i in local(a)[0]+1 if a[i]>=.5]


def build(out,k,ym):
    ans={}
    def load(folder):
        with np.load(out/folder/k/"raw.npz",allow_pickle=False) as z:
            return dict(z)
    def events(folder):
        return read(out/folder/k/"events.json")
    with np.load(out/"demucs-cuda"/k/"raw.npz",allow_pickle=False) as f:
        ans["R0F"]=[e for _,e in envelope(f["flux"],.01)]
    r=load("dsh-cpu")
    peaks=envelope(r["env"],512/22050)
    ans["R1E"]=[e for _,e in peaks]
    ans["R1F"]=[e._replace(p=int(round(r["f0"][i]))) for i,e in peaks if r["conf"][i]>=.06]
    ans["R1S"]=[e._replace(p=int(round(r["pitch"][np.argmax(r["salience"][:,i])])))
                for i,e in peaks if r["salience"][:,i].max()>0]
    for name,a in events("dsh-cpu").items():
        ans[name]=[E(t,p,t+d) for t,p,d in a]
    ans["Y0"]=[E(e["start_s"],-1 if e["is_drum"] else e["pitch"],e["end_s"],e["source"])
               for e in events(ym)]
    for folder,letter in (("bp-cpu","B"),("stems-cpu","S")):
        data=load(folder)
        axis=data["time"]
        groups=[[],[],[]]
        for source,seq in events(folder).items():
            x=data[source+"_onset"]
            ii,jj=local(x)
            groups[0].extend(E(float(axis[i]),int(j+21),None,source,float(x[i,j]))
                             for i,j in zip(ii+1,jj) if letter=="B" or x[i,j]>=.5)
            for z,a in enumerate(seq,1):
                groups[z].extend(E(t,p,e,source,v) for t,p,e,v in a)
        for n,a in enumerate(groups):
            name=letter+str(n)
            if letter=="S":
                ans[name+"raw"]=a
                ans[name]=merge(a)
            else:
                if n==0:
                    all_peaks=a
                    a=[e for e in a if e.score>=.5]
                ans[name]=a
                def remap(t):
                    if t is None:
                        return None
                    j=np.searchsorted(axis,t)
                    assert axis[j]==t
                    return float(data["sample"][j])
                ans[name+"s"]=[e._replace(t=remap(e.t),end=remap(e.end)) for e in a]
    return {name:sorted(a,key=lambda e:e.t) for name,a in ans.items()},all_peaks
