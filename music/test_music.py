import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from corpus import FOLD, cases
from evaluate import compare, folds, predict
from extract import bands
from grid_study import grid_hits, sparse_cells
from frame_study import match as assign_times, sparse_counts, original
from space_study import rerank
from phrase_study import contrast
from stack_study import split
from pairs import base, grid, labels, match, muq_features, stems_features
from theme import similarities


class TestMusic(unittest.TestCase):
    def test_excludes_wrong_manifest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "cases.json").write_text(json.dumps([{"id": "other", "slot": 5}]))
            with self.assertRaises(ValueError):
                cases(root)

    def test_grouping(self):
        songs = np.repeat(list(FOLD), 2)
        counts = np.zeros(len(songs))
        for train, test in folds(songs):
            self.assertTrue(set(songs[train]).isdisjoint(songs[test]))
            counts += test
        np.testing.assert_array_equal(counts, 1)

    def test_nested_exclusions(self):
        rows = [{"id": k} for k in FOLD for _ in range(2)]
        for outer in range(5):
            for held in range(5):
                second = held if held != outer else (outer+1) % 5
                train, test = split(rows, outer, second)
                self.assertEqual({FOLD[r["id"]] for r in test}, {outer, second})
                self.assertEqual({FOLD[r["id"]] for r in train}, set(range(5)) - {outer, second})
        with self.assertRaises(ValueError):
            split(rows, 0, 0)

    def test_ignore_spans_and_ambiguous_distances(self):
        r = {"times": [.4, .63, 1.2], "spans": [[1.18, 1.4]]}
        yes, no = labels(r, np.arange(20)/10, np.ones(20))
        self.assertEqual(np.flatnonzero(yes).tolist(), [4])
        self.assertTrue(no[10])
        self.assertFalse(no[6] or no[14])

    def test_same_tier_within_window_and_unique(self):
        i = np.arange(64)
        good = np.isin(i, [4, 8, 13, 30])
        bad = np.isin(i, [12, 15, 27, 34])
        v = np.ones(64)
        v[27] = 2
        self.assertEqual(list(match(i/10, v, good, bad)), [(4, 12), (13, 15)])

    def test_time_grid_and_silence(self):
        with self.assertRaises(ValueError):
            grid(100, 0)
        t = grid(201, 100)
        np.testing.assert_allclose(t, grid(201, 200))
        a = bands(np.zeros(32000, "f"))
        for mat in (base(a, t), muq_features(np.zeros((50, 3, 8)), t),
                    stems_features(np.zeros((201, 4, 7)), t)):
            self.assertEqual(len(mat), len(t))
            self.assertTrue(np.isfinite(mat).all())

    def test_grid_reachable_and_sparse(self):
        t = np.arange(34) / 10
        ref = np.array([.105, .119, .36, 1.6])
        self.assertEqual(np.flatnonzero(grid_hits(t, ref)).tolist(), [1, 16])
        self.assertEqual(sparse_cells(t, ref).sum(), 32)
        with self.assertRaises(ValueError):
            grid_hits(t/3, ref)

    def test_search_excludes_overlaps(self):
        x = np.random.default_rng(24).normal(size=(80, 12))
        x[52:64] = x[2:14]
        score = similarities(x, 2, 12)
        self.assertTrue(np.isneginf(score[:14]).all())
        self.assertEqual(score.argmax(), 52)

    def test_symmetric_training_and_ties(self):
        songs = np.array(list(FOLD))
        z = np.ones((len(songs), 2))
        z[0] = 0
        scores = predict(z, songs)
        self.assertEqual(scores[0], .5)
        np.testing.assert_array_equal(scores[1:], 1)

    def test_equal_weight_per_song(self):
        stats = compare(np.array(["a", "b", "b"]), np.zeros(3), np.array([1, 0, 0]))
        self.assertAlmostEqual(stats["delta"], .5)
        self.assertAlmostEqual(stats["micro"], 1/3)
        self.assertEqual(stats["won"], 1)

    def test_one_to_one_frame_matching(self):
        self.assertEqual(assign_times([1., 1.1], [.98, 1.02, 1.1]).tolist(),
                         [True, False, True])
        self.assertEqual(assign_times([1., 1.01], [1.]).sum(), 1)
        self.assertEqual(original(np.zeros((500, 16), dtype="f"), 200).shape, (500, 112))

    def test_sparse_complete_windows_only(self):
        row = {"times": np.array([1., 2.]), "bpm": 200, "y": range(302)}
        pred = np.array([.1, 1., 2., 2.5])
        self.assertEqual(sparse_counts(row, pred, assign_times(row["times"], pred)), (1, 2))

    def test_fixed_count_rerank(self):
        peaks = np.array([[.2, .8], [.4, .55], [2.2, .48], [2.6, .38]])
        self.assertEqual(rerank(peaks, .50, 2, np.array([1., 0.])).tolist(), [.2, 2.2])
        self.assertEqual(rerank(peaks, .50, 2, np.zeros(2)).tolist(), [.2, .4])

    def test_two_holes_hidden_and_order_reversed(self):
        before = np.array([.4, .72, 1.101, 1.6, 1.92])
        after = np.array([.4, .72, 1.402, 1.6, 1.92])
        z = contrast(before, 1.1, 1.4, .32)
        self.assertGreater(abs(z).sum(), 0)
        np.testing.assert_array_equal(z, contrast(after, 1.1, 1.4, .32))
        np.testing.assert_array_equal(z, -contrast(before, 1.4, 1.1, .32))


if __name__ == "__main__":
    unittest.main()
