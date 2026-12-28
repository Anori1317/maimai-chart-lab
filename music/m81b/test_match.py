import itertools
import random
import unittest
from match import E,match,merge,increments


class Validation(unittest.TestCase):
    def test_exhaustive_small(self):
        rng=random.Random(8041)
        for _ in range(80):
            a,b=[[E(rng.randrange(12)/100,60) for i in range(4)] for j in range(2)]
            result=match(a,b)
            def value(links):
                return len(links),-round(sum(abs(a[i].t-b[j].t) for i,j in links),9)
            def brute(i,free):
                if i==len(a):
                    yield []
                    return
                yield from brute(i+1,free)
                for j in free:
                    if abs(a[i].t-b[j].t)<=.025:
                        for x in brute(i+1,free-{j}):
                            yield [(i,j)]+x
            self.assertEqual(value(result.items()),max(map(value,brute(0,set(range(4))))))
            n=0
            for j,(_,inc) in enumerate(increments(a,b,.025),1):
                n+=inc
                self.assertEqual(n,len(match(a,b[:j])))

    def test_boundary_and_pitch(self):
        self.assertEqual(match([E(1,64),E(1.04,64)],[E(1.025,64)]),{1:0})
        self.assertEqual(match([E(1,60)],[E(1.025,60),E(1,61)]),{0:0})
        self.assertEqual(len(match([E(1,60),E(1.04,60)],[E(1.019,60),E(.98,60)])),2)

    def test_no_chain(self):
        a=merge([E(0,65,src="a"),E(.006,65,src="b"),E(.013,65,src="c"),E(.009,65,src="a")])
        self.assertEqual([e.t for e in a],[0,.009])
        self.assertEqual(a[0].src,"a+b")


if __name__=="__main__":
    unittest.main()
