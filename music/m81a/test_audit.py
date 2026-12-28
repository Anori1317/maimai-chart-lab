"""Small offline contract tests; audit.py checks the actual persisted outputs."""
import unittest

import numpy as np

from audit import duplicate_pairs, map_bp


class Clocks(unittest.TestCase):
    def test_two_clocks_at_window_boundary(self):
        i = np.arange(144)
        official = i*256/22050
        physical = (i//142*36164+i%142*256)/22050
        event = {"id":7, "start_s":official[141], "end_s":official[142]}
        row, = map_bp([event],official,physical)
        self.assertEqual(row["start_frame"],141)
        self.assertEqual(row["sample_end_s"],36164/22050)
        self.assertNotEqual(event["end_s"],row["sample_end_s"])

    def test_no_silent_rounding(self):
        axis = np.arange(5)/100
        with self.assertRaises(ValueError):
            map_bp([{"id":0,"start_s":.015,"end_s":.03}],axis,axis)
        with self.assertRaises(ValueError):
            map_bp([],axis[::-1],axis)

    def test_duplicates_are_diagnostic(self):
        rows = [(0,60,.01),(1,60,.03),(1,60,.04),(2,61,.04),(2,60,.115)]
        self.assertEqual(duplicate_pairs(rows),2)
        self.assertEqual(duplicate_pairs(rows,True),1)
        self.assertEqual(len(rows),5)


if __name__=="__main__":
    unittest.main()
