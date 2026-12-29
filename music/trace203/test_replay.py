import csv
import unittest
from collections import Counter
import numpy as np
from replay import trace, propose, BASE, ROOT, digest, read

OUT=ROOT/"outputs/trace203"

def rows(name):
    with (OUT/(name+".csv")).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

class ReplayTests(unittest.TestCase):
    def replay(self,t):
        peaks=np.column_stack((t,[.9,.2,.9,.2,.9][:len(t)]))
        b,w,log=trace(peaks,.5,150)
        base,windows,_=propose(peaks,.5,150)
        np.testing.assert_array_equal(b,base)
        np.testing.assert_array_equal(w,windows)
        return log

    def test_gates(self):
        self.assertEqual(self.replay([0,.05,.5])[1]["reason"],"range")
        self.assertEqual(self.replay([0,.05,.2])[1]["reason"],"center")

    def test_endpoint(self):
        log=self.replay([0,.1,.2,.3,.4])
        rejected,=[a for a in log.values() if a["reason"]=="overlap"]
        self.assertEqual(list(rejected["shared"].values()),[[.2]])

    def test_totals(self):
        for f,h in read(OUT/"manifest.json").items():
            self.assertEqual(digest(ROOT/f),h)
        g,p,e,w=map(rows,["groups","peaks","conflicts","winners"])
        self.assertEqual((len(g),len(p),len(e),len(w)),(203,210,199,184))
        self.assertEqual(len(set((x["id"],x["slot"],x["idx"]) for x in p)),210)
        self.assertEqual(sum(int(x["blocker_count"]) for x in p),len(e))
        self.assertEqual(sum(int(x["targets"]) for x in w),len(e))
        for unit,data in [("group",g),("peak",p)]:
            for by in ["fold","id","interval","all"]:
                tab=[x for x in rows("summary") if x["unit"]==unit and x["by"]==by]
                self.assertEqual(sum(int(x["n"]) for x in tab),len(data))
                for x in tab:
                    counts=Counter(a["reason"] for a in data if by=="all" or a[by]==x["value"])
                    self.assertEqual(sum(counts.values()),int(x["n"]))
                    for k,v in counts.items():
                        self.assertEqual(int(x[k]),v)

    def test_later_winners(self):
        edges=rows("conflicts")
        for x in edges:
            self.assertEqual(x["shared_n"]=="1",x["start"]==x["win_end"] or x["end"]==x["win_start"])
        cache={}
        later=early=final=0
        for a in rows("peaks"):
            if a["reason"]!="overlap":
                continue
            tag=a["id"]+"-"+a["slot"]
            if tag not in cache:
                with np.load(BASE/(tag+".npz")) as f:
                    cache[tag]=f["windows"]
            l,r=float(a["start"]),float(a["end"])
            hits=[(u,v) for u,v,_ in cache[tag] if u<=r and v>=l]
            later+=len(hits)>int(a["blocker_count"])
            early+=all(x["shared_n"]=="1" for x in edges if x["group"]==a["group"])
            final+=all(u==r or v==l for u,v in hits)
        self.assertEqual((later,early,final),(43,110,108))
