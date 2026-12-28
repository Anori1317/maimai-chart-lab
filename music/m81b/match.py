"""Ordered one-to-one event matching, and exact prefix counts for PR."""
from collections import defaultdict
from typing import NamedTuple
from bisect import bisect_left,bisect_right


class E(NamedTuple):
    t: float
    p: int
    end: float|None = None
    src: str = ""
    score: float = 1.


def match(ref, pred, tol=.025, key=lambda e:e.p):
    """Max cardinality then min L1. Sorting both sides is optimal on the line."""
    groups=defaultdict(lambda:[[],[]])
    for s,seq in enumerate((ref,pred)):
        for i,e in enumerate(seq):
            groups[key(e)][s].append((e.t,i))
    ans={}
    for aa,bb in groups.values():
        if not aa or not bb:
            continue
        aa.sort()
        bb.sort()
        # Split at gaps larger than tolerance to bound time and memory.
        cluster=[[],[]]
        prev=-10
        for t,s,i in sorted([(t,s,i) for s,arr in enumerate((aa,bb)) for t,i in arr]):
            if t-prev>tol+1e-10:
                _dp(*cluster,tol,ans)
                cluster=[[],[]]
            cluster[s].append((t,i))
            prev=t
        _dp(*cluster,tol,ans)
    return ans


def _dp(a,b,tol,ans):
    if not a or not b:
        return
    prev=[(0,0.,())]*(len(b)+1)
    for x,i in a:
        row=[prev[0]]
        for j,(y,k) in enumerate(b):
            best=max(prev[j+1],row[-1])
            if abs(x-y)<=tol+1e-10:
                n,c,p=prev[j]
                best=max(best,(n+1,c-abs(x-y),p+((i,k),)))
            row.append(best)
        prev=row
    ans.update(prev[-1][2])


def times(seq):
    return [E(t,0) for t in sorted({x.t for x in seq})]


def increments(ref,peaks,tol,only_time=False):
    # Each inserted vertex can increase cardinality by at most one.
    # An augmenting path reroutes earlier matches, so this is not greedy AP.
    bins=defaultdict(list)
    for i,e in enumerate(ref):
        bins[e.p].append((e.t,i))
    for a in bins.values():
        a.sort()
    if only_time:
        pool={}
        for e in peaks:
            pool[e.t]=max(pool.get(e.t,0.),e.score)
        peaks=[E(t,0,score=v) for t,v in pool.items()]
    used={}
    def insert(candidates,seen):
        for k in candidates:
            if k in seen:
                continue
            seen.add(k)
            if k not in used or insert(used[k],seen):
                used[k]=candidates
                return True
        return False
    for e in sorted(peaks,key=lambda x:-x.score):
        a=bins[e.p]
        l=bisect_left(a,(e.t-tol-1e-10,-1))
        r=bisect_right(a,(e.t+tol+1e-10,10**8))
        yield e.score,int(l<r and insert([k for _,k in a[l:r]],set()))


def merge(seq):
    """Cross-stem, same pitch, 10 ms from anchor, one per source."""
    pool=defaultdict(list)
    for e in sorted(seq):
        pool[e.p].append(e)
    res=[]
    for a in pool.values():
        while a:
            anchor=a.pop(0)
            sources=[anchor.src]
            for x in a.copy():
                if x.t-anchor.t>.0100000001:
                    break
                if x.src not in sources:
                    sources.append(x.src)
                    a.remove(x)
            res.append(anchor._replace(src="+".join(sources)))
    return sorted(res)
