import unittest
from experiment import (np,check_split,normalize,impact,factor,assign,group_scores,
                        FOLD,FOLDS,outer,WORK,read)


class Tests(unittest.TestCase):
    def test_no_compounding_and_conflicts(self):
        self.assertEqual(factor(1,1,0,0,0),(3,0))
        self.assertEqual(factor(0,0,2,1,1),(3,0))
        self.assertEqual(factor(0,0,0,1,1),(3,0))
        self.assertEqual(factor(0,0,0,1,0),(1,0))
        self.assertEqual(factor(1,1,1,1,1),(1,1))
        self.assertEqual(factor(0,1,1,0,0),(1,1))
        self.assertEqual(factor(1,0,0,0,0),(1,0))

    def test_normalization(self):
        w=normalize(["x","x","x","y"],[3,1,1,3])
        np.testing.assert_allclose(w,[.3,.1,.1,.5])
        for mask in [[0,1,2],[3]]:
            self.assertAlmostEqual(np.tile(w[mask],2).sum(),1)

    def test_open_pause(self):
        t=np.array([0.,.2,.3,.4,.7])
        b=t[1:4]
        z=list(impact(t,b,[t[3]+.025,.52,t[4]-.025]))
        self.assertEqual([a["dirty"] for a in z],[0,1,0])
        self.assertEqual((z[1]["broken"],z[1]["mult"]),(1,3))
        q=next(impact(t,b[[0,2]],[.3]))
        self.assertEqual((q["positive"],q["fixed"],q["mult"]),(1,1,3))
        self.assertEqual(next(impact(t,np.r_[b,.51],[.57]))["mult"],1)

    def test_inner_exclusion(self):
        rows=[dict(id=s) for s in FOLD]
        for k in range(5):
            train,val,test=outer(rows,k)
            self.assertEqual({r["id"] for r in test},set(FOLDS[k]))
            for r in train:
                i=FOLD[r["id"]]
                check_split(k,i,set(range(5))-{i,k,(k+1)%5})
                for bad in (i,k,(k+1)%5):
                    with self.assertRaises(ValueError):
                        check_split(k,i,[bad,(bad+1)%5])

    def test_short_group(self):
        t=np.array([0.,.2,.23,.26,.60])
        self.assertTrue(next(impact(t,t[[1,3]],[.23]))["fixed"])
        self.assertFalse(list(impact(t,t[1:4],[.215]))[0]["positive"])


if __name__=="__main__":
    unittest.main()
