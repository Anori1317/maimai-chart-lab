import unittest,io,csv
from score13 import *
class Checks(unittest.TestCase):
    def test_grid(self):
        def shifted(x):
            return [q['T'] for q in time_shift([dict(ms=a,lead=b) for a,b in x])]
        self.assertEqual(shifted([(0,'M'),(30,'P'),(60,'D'),(90,'M'),(140,'P'),(11990,'M')]),[0,30,70,100,140,11990])
        self.assertEqual(shifted([(0,'PM'),(30,'M'),(60,'P')]),[0,30,60])
        self.assertEqual(shifted([(0,'PM'),(40,'P')]),[10,40])
    def test_data(self):
        for i in range(8):
            x,y,z=fixture(i)
            self.assertEqual(read(W/f'ref{i}.json'),z)
            self.assertEqual(len(z['events']),32)
            for raw,n in [(x,'s'),(y,'drum')]:
                self.assertTrue(np.array_equal(raw,np.load(W/f'{n}{i}.npy')))
            self.assertTrue(not np.any(y[:64000]))
            self.assertTrue(not np.any(y[256000:]))
    def test_match(self):
        self.assertEqual(pair([0,30,60],[14,15,36,70],25),{0:0,1:2,2:3})
        self.assertEqual(pair([0,30],[10],10),{0:0})
class Results(unittest.TestCase):
    def test_predict(self):
        ev=locked()
        self.assertEqual(len(ev),16)
        for i in range(8):
            self.assertEqual(detect(i),ev['PM',i]+ev['PMD',i])
    def test_results(self):
        ev=locked()
        for mode,folder in [('T',O),('B',Z)]:
            out,gate=evaluate(mode,ev)
            self.assertEqual(gate,read(folder/'gate.json'))
            for key,rr in out.items():
                if not rr:continue
                b=io.StringIO(newline='')
                w=csv.DictWriter(b,list(dict.fromkeys(k for v in rr for k in v)))
                w.writeheader();w.writerows(rr)
                self.assertEqual(b.getvalue().encode('utf-8-sig'),(folder/'tables'/(key+'.csv')).read_bytes())
            for (pool,i,tol),rr in group(out['cases'],'pool id tol').items():
                a,b=rr
                self.assertEqual(a['tp']+b['gained']-b['lost'],b['tp'])
                self.assertEqual(b['n'],b['tp']+b['fp'])
                self.assertEqual(a['n']-b['n'],0 if mode=='T' else sum(q['drop'] for q in ev[pool,i]))
                self.assertEqual(b['tp']+b['fn'],32)
if __name__=='__main__':unittest.main()
