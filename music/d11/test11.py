import unittest,io,csv
from score11 import *
class Unit(unittest.TestCase):
    def test_match(self):
        self.assertEqual(pair([0,30,60],[20,40,60],25),{0:0,1:1,2:2})
        self.assertEqual(pair([0,30],[20],25),{1:0})
        self.assertEqual(pair([0,40],[25],10),{})
        self.assertEqual(pair([10],[35],25),{0:0})
    def test_abstain(self):
        q=dict(src='M',base=1.,peak=1.,hf=.2,sharp=.2,tail=.2)
        self.assertTrue(drop(q))
        for change in [dict(src='MP'),dict(tail=.55),dict(base=0.),dict(peak=1.21),dict(sharp=.28)]:
            self.assertFalse(drop(dict(q,**change)))
    def test_signals(self):
        for i in range(8):
            x,z=generate(i)
            self.assertEqual(z,read(W/f'ref{i}.json'))
            self.assertTrue(np.array_equal(x,np.load(W/f's{i}.npy')))
            self.assertEqual(len(z['events']),17)
            self.assertTrue(not x[(11000+4000)*16:].any())
class Complete(unittest.TestCase):
    def test_replay(self):
        for i in range(8):
            x=np.load(W/f's{i}.npy')
            with np.load(W/f'm{i}.npz') as c:
                a=d.merge(d.pitch(c['onset'],1)+d.pitch(c['onset2'],2)+d.mix(x))
            self.assertEqual(decide(x,a),read(W/f'pred{i}.json'))
    def test_tables(self):
        r,gate=run()
        self.assertEqual(read(O/'gate.json'),gate)
        for k,rr in r.items():
            if not rr:continue
            b=io.StringIO(newline='')
            w=csv.DictWriter(b,list(dict.fromkeys(k for z in rr for k in z)))
            w.writeheader();w.writerows(rr)
            self.assertEqual(b.getvalue().encode('utf-8-sig'),(O/'tables'/(k+'.csv')).read_bytes())
        for v in r['cases']:
            self.assertEqual(v['tp']+v['fn'],17)
            self.assertEqual(v['tp']+v['fp'],v['pred'])
            self.assertLessEqual(v['release_fp'],v['fp'])
if __name__=='__main__':unittest.main()
