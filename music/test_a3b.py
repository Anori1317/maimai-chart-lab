import unittest
import numpy as np

from a3b import augment, choose_cut, frames_at, support
from a3b_report import pr, ranks


class ContinuityTests(unittest.TestCase):
    def test_descending_midrank(self):
        values = np.array([.3,.8,.8,.1])
        np.testing.assert_array_equal(ranks(values),[3,1.5,1.5,4])

    def test_average_precision_groups_ties(self):
        y = np.array([1,0,0,1])
        scores = np.array([.7,.7,.5,.3])
        ap, precision, recall, cuts = pr(y,scores)
        self.assertAlmostEqual(ap,.5)
        np.testing.assert_array_equal(recall,[1,.5,.5,0])
        np.testing.assert_allclose(precision,[.5,1/3,.5,1])
        self.assertTrue(np.isnan(cuts[-1]))

    def test_nearest_anchors_and_both_window_edges(self):
        base = np.array([.01,.06,.14,.20])
        s = np.zeros((21,4,7))
        s[:,1:,1] = 900
        s[[5,11,14],0,4] = [8,5,7]
        s[12,0,4] = 10  # 20 ms from centre, not in window
        times, points = support(base,np.array([.10]),s)
        np.testing.assert_allclose(times,[[.06,.10,.14]])
        np.testing.assert_allclose(points[0,:,0],[20/21,18/21,19/21])
        np.testing.assert_array_equal(points[0,:,1:],0)

    def test_alternating_sources_do_not_provide_joint_support(self):
        s = np.zeros((13,4,7))
        s[[0,6,12],[1,2,1],4] = 4
        base = np.array([.0,.12])
        win = np.array([[0,.12,.06]])
        x = np.ones((1,46))
        first = augment(x,base,win,s)
        self.assertEqual(first.shape,(1,47))
        np.testing.assert_array_equal(first[:,:-1],x)
        self.assertEqual(first[0,-1],0)
        s[6,1,4] = 4
        self.assertEqual(augment(x,base,win,s)[0,-1],1)

    def test_empty_and_invalid_times(self):
        s = np.zeros((23,4,7))
        self.assertEqual(support(np.array([.04,.2]),np.array([]),s)[1].shape,(0,3,4))
        for sec in (.0,.04,.2,.21):
            with self.assertRaises(ValueError):
                support(np.array([.04,.2]),np.array([sec]),s)
        with self.assertRaises(ValueError):
            frames_at(np.array([.051]),23)

    def test_guard_and_ties(self):
        t = np.array([0,.2,.3,.4,.9])
        cut,table = choose_cut([("a",t,t,np.array([.65]),np.array([.84]))])
        self.assertEqual(cut,1.01)
        self.assertLess(table[0]["f1"],table[-1]["f1"])
        cut,_ = choose_cut([("a",t,np.delete(t,2),np.array([.3]),np.array([.85]))])
        self.assertEqual(cut,.8)  # strict greater than the cut
