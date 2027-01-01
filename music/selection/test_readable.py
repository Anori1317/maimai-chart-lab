"""Synthetic round trips. No song files, weights or project runtime needed."""
from fractions import Fraction
from random import Random
import re
import unittest
from readable import export_slot

def parse(body):
    text = ''.join(body.split())
    tokens = re.findall(r'\([0-9.]+\)|\{\d+\}|[1-8]?,|E', text)
    assert ''.join(tokens) == text and tokens[-1] == 'E'
    events, clocks = [], []
    now = Fraction(0)
    for item in tokens[:-1]:
        if item.startswith('('):
            bpm = Fraction(item[1:-1])
            clocks.append((now, bpm))
        elif item.startswith('{'):
            subdivision = int(item[1:-1])
        else:
            if item != ',':
                events.append((now, item[0]))
            now += Fraction(240000, subdivision) / bpm
    return events, clocks

class RoundTrip(unittest.TestCase):
    def verify(self, expected, clocks):
        body, stats = export_slot(expected, clocks, mode='exact')
        events, changes = parse(body)
        for before, after in ((expected, events), (clocks, changes)):
            self.assertEqual(len(before), len(after))
            for (t, k), (u, q) in zip(before, after):
                self.assertEqual(k, q)
                self.assertAlmostEqual(t, float(u), places=5)
        self.assertEqual(stats['moved'], 0)
        return body

    def test_uniform(self):
        for d in (4, 8, 12, 16, 24, 32, 48):
            body = self.verify([(i*240000/d/153, '3') for i in range(d)], [(0,153)])
            self.assertIn('{%d}' % d, body)
            self.assertEqual(body.count(','), d)

    def test_mixed_clock(self):
        rng = Random(7)
        for _ in range(64):
            t = 0
            events, clocks = [], []
            for bpm in rng.sample(range(80,241), 3):
                clocks.append((t, bpm))
                ticks = rng.randrange(3,33)*24
                for j in sorted(rng.sample(range(ticks), 18)):
                    events.append((t+j*60000/(96*bpm), str(rng.randint(1,8))))
                t += ticks*60000/(96*bpm)
            self.verify(events, clocks)

    def test_rest(self):
        body = self.verify([(0, '2'),(64000, '4')], [(0,120)])
        self.assertLess(body.count(','), 40)

    def test_reject(self):
        for seq in ([], [(0,'7/2')], [(1,'1')], [(0,'1'),(0,'2')], [(float('nan'),'3')]):
            with self.assertRaises(ValueError):
                export_slot(seq, [(0,120)], mode='exact')

if __name__ == '__main__':
    unittest.main()
