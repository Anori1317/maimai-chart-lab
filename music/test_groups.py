import unittest
import numpy as np

from groups import assess, assign, local_target, runs, keep
from frame_study import match
from templates import proposals, reference, patch
from repeat import candidates, next_target


class TestGroups(unittest.TestCase):
    def setUp(self):
        self.t = np.array([.2, .5, .6, .7, 1.])

    def test_bounded_run(self):
        self.assertEqual(list(runs(self.t)), [(1, 3)])
        self.assertEqual(list(runs(self.t[1:])), [])
        self.assertEqual(list(runs(np.array([.1, .3, .4, .505, .9]))), [])

    def test_seed_search_without_future_reference(self):
        self.assertEqual(len(candidates(1., .1, 3, .4, 2.6)), 0)
        opts = candidates(1., .1, 3, .4, 4.)
        np.testing.assert_allclose(opts[[0, -1]], [1.4, 2.6])
        spans = [(1., .1, 3), (1.5, .08, 3), (2., .1, 4), (2.6, .1, 3)]
        self.assertEqual(next_target(spans, 0, .4), 2.6)
        self.assertIsNone(next_target(spans, 0, .3))

    def test_clean_gap_and_inner_extra_are_distinct(self):
        for p, expected in [([.5, .6, .7], [1]*7),
                            ([.5, .6, .7, .8], [1, 1, 1, 1, 1, 0, 0]),
                            ([.5, .55, .6, .7], [1, 1, 1, 1, 0, 1, 0]),
                            ([.5, .7], [1, 1, 1, 0, 0, 1, 0])]:
            pred = np.array(p)
            idx, hit = assign(self.t, pred)
            np.testing.assert_array_equal(hit, match(self.t, pred))
            self.assertEqual(assess(self.t, pred, idx).tolist(), expected)

    def test_nearest_and_budget(self):
        p = np.array([.48, .51, .6, .71])
        np.testing.assert_array_equal(local_target(p, self.t), [False, True, True, True])
        np.testing.assert_allclose(keep(p[:, None], np.array([.1, .9, .5, .3]), 2), [.51, .6])

    def test_template_candidates_have_no_chart_inputs(self):
        t = np.arange(0, 2, .1)
        meta, x = proposals(np.c_[t, np.ones(len(t))], .4, 2)
        labels = reference(meta, self.t)
        self.assertEqual(labels.sum(), 1)
        np.testing.assert_allclose(meta[labels][0], [.5, .7, 3])
        self.assertEqual(x.shape, (len(meta), 43))

    def test_template_patch_preserves_outside_and_resolves_conflicts(self):
        p = np.array([.2, .4, .55, .68, .8, 1., 2.])
        meta = np.array([[.5, .7, 3], [.6, 1., 3], [1.3, 1.5, 3]])
        out, selected = patch(p, meta, np.array([.7, .5, .1]), .45)
        self.assertEqual(selected, [0])
        np.testing.assert_allclose(out, self.t.tolist()+[2.])
        np.testing.assert_array_equal(patch(p, meta, np.zeros(3), .1)[0], p)
