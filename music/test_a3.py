import itertools
import unittest

import numpy as np

from a3_gap import propose, merge, oracle, group_scores, preference
from a3_study import outer
from corpus import FOLD
from groups import assess, assign


class GapTests(unittest.TestCase):
    def test_disjoint(self):
        p = np.array([[.2,.8],[.3,.7],[.4,.29],[.5,.8],[.6,.75],
                      [.7,.32],[.8,.9],[1.,.9],[1.1,.39],[1.2,.84]])
        b, w, x = propose(p, .5, 150)
        np.testing.assert_array_equal(b,p[p[:,1]>=.5,0])
        self.assertGreater(len(w),0)
        self.assertEqual(x.shape, (len(w),46))
        self.assertTrue(np.all(w[:,0] < w[:,2]))
        self.assertTrue(np.all(w[:,2] < w[:,1]))
        self.assertTrue(np.all(w[1:,0]>w[:-1,1]))
        self.assertTrue(np.isin(w[:,2],p[p[:,1]<.5,0]).all())
        self.assertEqual(len(propose(p,.1,150)[1]),0)
        self.assertEqual(len(propose(p,.91,150)[1]),0)

    def test_lone_endpoints(self):
        p = np.array([[.2,.8],[.3,.4],[.4,.7]])
        self.assertAlmostEqual(propose(p,.5,150)[1][0,2],.3)
        self.assertEqual(len(propose(p+[.04,0],.5,150)[1]),0)
        with self.assertRaises(ValueError):
            propose(np.array([[.1,.6],[.11,.4]]),.5,150)

    def test_equality_and_gap(self):
        t = np.array([0,.2,.24,.28,.5])
        b = np.array([.2,.28])
        opt = np.array([.24,.35])
        np.testing.assert_array_equal(preference(t,b,opt),[True,False])
        best, reach = oracle(t,b,opt)
        np.testing.assert_array_equal(best,[.24])
        self.assertEqual(reach,{3})
        self.assertEqual(oracle(t,merge(b,[.35]),opt[:1])[1],set())

    def test_dp_against_exhaustive(self):
        rng = np.random.default_rng(145)
        for delta in [.025,.04,.065,.1,.15]:
            t = np.r_[0., .3+delta*np.arange(4), 1.1+delta*np.arange(3), 2.]
            for _ in range(12):
                pool = np.sort(np.r_[t+rng.uniform(-.027,.027,len(t)), .46,.9,1.65])
                mask = rng.permutation(len(pool))<5
                b, opts = pool[~mask],pool[mask]
                def check(p):
                    idx = assign(t,p)[0]
                    rows = group_scores(t,p,idx)
                    good = {j for i,j,ok,n in rows if ok}
                    self.assertEqual(len(good),assess(t,p,idx)[-1])
                    return good
                base = check(b)
                union = set()
                scores = []
                for flags in itertools.product([False,True],repeat=len(opts)):
                    subset = opts[list(flags)]
                    good = check(merge(b,subset))
                    union |= good
                    scores.append((len(good),len(good&base),-len(subset)))
                best, reachable = oracle(t,b,opts)
                got = check(merge(b,best))
                self.assertEqual(union,reachable)
                self.assertEqual((len(got),len(got&base),-len(best)),max(scores))

    def test_group_split(self):
        rows = [dict(id=s,slot=i) for s in FOLD for i in [5,6]]
        for k in range(5):
            tr, val, test = [{FOLD[r["id"]] for r in x} for x in outer(rows,k)]
            self.assertEqual(test,{k})
            self.assertEqual(val,{(k+1)%5})
            self.assertEqual(tr,set(range(5))-val-test)
