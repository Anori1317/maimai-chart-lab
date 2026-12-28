import unittest
import numpy as np

from audit_onsets import inspect, narrower


class TestAudit(unittest.TestCase):
    def test_miss_reasons(self):
        t = np.array([.1, .13, .3, .33, .5, .7])
        peaks = np.array([[.11,.9], [.31,.9], [.35,.1], [.5,.1]])
        self.assertEqual(inspect(t, peaks, .5)[4],
                         {1:"neighbor", 3:"both", 4:"weak", 5:"absent"})

    def test_spacing_boundary(self):
        for d, expected in [(.04,"other"), (.0399,"fast")]:
            t = np.r_[17., 17.28+np.arange(4)*d, 18.]
            row = inspect(t, np.c_[t, np.ones(len(t))], .5)[5][0]
            self.assertEqual(row["band"], expected)

    def test_error_precedence(self):
        t = np.array([.1,.4,.5,.6,1.])
        for p, state in [([.4,.6,.8],"missing"), ([.4,.45,.5,.6,.8],"inside"),
                         ([.4,.5,.6,.8],"after"), ([.4,.5,.6],"passed")]:
            row = inspect(t, np.c_[p,np.ones(len(p))], .5)[5][0]
            self.assertEqual(row["state"], state)
            self.assertEqual(row["gap_extra"], int(state != "passed"))

    def test_narrow_is_one_to_one(self):
        self.assertEqual(narrower(np.array([.01,.02,.2]), np.array([.015,.22])).tolist(),
                         [0,-1,-1])
