"""One-to-one chart metrics. Predictions are frozen before evaluation."""
import numpy as np
from numba import njit
from base import groups,f1,guard
@njit
def assign(t,p):
    a=np.full(len(t),-1,np.int64);h=np.zeros(len(p),np.bool_)
    j=0
    for i in range(len(t)):
        while j<len(p) and p[j]<t[i]-.025:j+=1
        if j<len(p) and p[j]<=t[i]+.025:
            a[i]=j;h[j]=True;j+=1
    return a,h
@njit
def ap(scores,y):
    positives=y.sum()
    if positives==0:return np.nan
    ind=np.argsort(-scores)
    tp=0;last=0;total=0.
    for k,j in enumerate(ind):
        tp+=int(y[j])
        if k+1==len(ind) or scores[ind[k+1]]!=scores[j]:
            total+=(tp-last)*tp/(k+1)
            last=tp
    return total/positives

@njit
def windows(p,v):
    vals=np.empty(len(p)*10)
    tags=np.empty(len(p)*10,np.int64)
    n=0
    for i in range(len(p)-2):
        low=1.;high=0.;score=v[i]
        for j in range(i+1,min(i+12,len(p))):
            gap=p[j]-p[j-1]
            low=min(low,gap);high=max(high,gap)
            if high>.225000001 or high-low>.040000001:break
            score=min(score,v[j])
            if j-i>=2:
                vals[n]=score;tags[n]=i*16+j-i;n+=1
    return vals[:n],tags[:n]

@njit
def assess(t,rs,p,a,ref):
    # missing groups are partitioned by full-pool coverage.
    n=len(rs)
    complete=exact=clean=passed=cap=miss_cap=miss_sel=gap_fp=0
    fast=fastcap=fastok=0
    for i,j in rs:
        ok=(a[i:j+1]>=0).all()
        possible=(ref[i:j+1]>=0).all()
        strict=ok and a[j]-a[i]==j-i
        lo=np.searchsorted(p,t[j]+.025,side='right')
        hi=np.searchsorted(p,t[j+1]-.025,side='left')
        silent=lo>=hi
        complete+=ok;exact+=strict;clean+=silent;passed+=strict and silent
        cap+=possible;gap_fp+=max(0,hi-lo)
        miss_cap+=not ok and not possible
        miss_sel+=not ok and possible
        if t[i+1]-t[i]<.080-1e-8:
            fast+=1;fastcap+=possible;fastok+=strict and silent
    return n,complete,exact,clean,passed,cap,miss_cap,miss_sel,gap_fp,fast,fastcap,fastok

def ratio(a,b):return float(a/b) if b else None
def finite(z):return float(z) if np.isfinite(z) else None
def evaluate(t,rs,p,v,win,threshold,check=False):
    a,y=assign(t,p)
    scores,tags=win
    left=a[rs[:,0]];right=a[rs[:,1]];d=rs[:,1]-rs[:,0]
    # Require no internal unmatched reference, even if endpoints are consecutive in index space.
    miss=np.r_[0,np.cumsum(a<0)]
    ok=(right-left==d)&(miss[rs[:,1]+1]==miss[rs[:,0]])
    positive=np.isin(tags,left[ok]*16+d[ok])
    keep=p[v>=threshold]
    idx,h=assign(t,keep)
    n,c,e,z,w,cap,mc,ms,extra,fast,fc,fw=assess(t,rs,keep,idx,a)
    if check:
        b,hh=groups.assign(t,keep)
        original=groups.assess(t,keep,b)
        guard(np.array_equal(idx,b) and np.array_equal(hh,h) and [n,c,e,z,w]==[int(original[j]) for j in (0,3,4,5,6)],'M7 parity')
    guard(mc+ms+c==n and y.sum()>=h.sum(),'coverage')
    v50=p[v>=.50]
    i50,h50=assign(t,v50)
    b50=assess(t,rs,v50,i50,a)
    return dict(ref=len(t),peaks=len(p),covered=int(y.sum()),point_ap=finite(ap(v,y)),coverage=ratio(y.sum(),len(t)),
        predictions=len(keep),hits=int(h.sum()),fp=int(len(keep)-h.sum()),lost=int(y.sum()-h.sum()),
        precision=ratio(h.sum(),len(keep)),recall=ratio(h.sum(),len(t)),f1=f1(int(h.sum()),len(keep),len(t)),
        runs=n,cap=cap,run_cover=ratio(cap,n),windows=len(tags),positive=int(positive.sum()),
        run_ap=finite(ap(scores,positive)),window_cover=ratio(positive.sum(),n),
        complete=c,exact=e,clean=z,passed=w,miss_candidate=mc,miss_selection=ms,inside=c-e,after=e-w,
        extras=extra,complete_rate=ratio(c,n),strict_rate=ratio(e,n),pass_rate=ratio(w,n),gap_error=ratio(n-z,n),
        fast=fast,fast_cover=ratio(fc,fast),fast_pass=ratio(fw,fast),
        f50=f1(int(h50.sum()),len(v50),len(t)),pass50=ratio(b50[4],n),gap50=ratio(n-b50[3],n))
