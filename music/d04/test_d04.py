import unittest
from blind import *
from measure import *
from summary import validate
class Protocol(unittest.TestCase):
    def test_peaks(self):
        a=np.zeros((1000,88),dtype=np.float32);b=a.copy()
        a[200:202,0]=.25;a[400,2]=.10;b[200,1]=.38;b[222,0]=.29
        a[199,4]=.7;b[800,3]=.9
        allp,above=raw(dict(onset=a,onset2=b))
        self.assertEqual(len(allp),3)
        self.assertEqual(len(above),1)
        self.assertAlmostEqual(above[0,1],.38)
        self.assertEqual(above[0,0],0)
    def test_joint(self):
        p=pack([[0,.9],[.06,.4],[.12,.8],[.18,.39],[.24,.7],[.5,.4]])
        d=pack([[.04,.8],[.18,.95],[.5,.8]])
        r=joint(p,.5,d)
        self.assertTrue(np.array_equal(r[:,0],[0,.12,.18,.24]))
        self.assertTrue(np.array_equal(joint(p,.5,d[:0]),p[p[:,1]>=.5]))
        self.assertTrue(np.array_equal(top(pack([[.1,.5],[.2,.5]]),1),[[.1,.5]]))
    def test_counter(self):
        t=np.array([0.,.2,.3,.4,.8])
        rs=list(groups.runs(t))
        p=pack([[.2,.9],[.21,.5],[.3,.6],[.4,.7],[.6,.5]])
        m=pack([[.2,.9],[.4,.7]])
        r=summarize(mark(t,rs,p),mark(t,rs,m),t,p)
        self.assertEqual((r['hit'],r['duplicates'],r['gap_break'],r['extras'],r['passed']),(3,1,1,1,0))
        self.assertEqual(r['added'],1)
        self.assertEqual(band(.080),'80_125')
        for v in (m,p,p[[0,2,3]]):
            a,b,out=mark(t,rs,v)
            self.assertEqual(groups.assess(t,v[:,0],a)[-1],out[0]['passed'])
    def test_categories(self):
        e=pack([]);q=pack([[.15,.8]])
        d=dict(Dall=e,D0=e,D1=e,Dn=q)
        self.assertEqual(cause(.15,d,-1),'nms')
        d.update(Dn=e,Dall=pack([[.15,.1]]))
        self.assertEqual(cause(.15,d,-1),'below')
        d.update(D1=q)
        self.assertEqual(cause(.11,d,-1),'late_or_early')
    def test_plan(self):
        items=plan()
        self.assertEqual(len(items),10)
        self.assertEqual(len({x['group'] for x in items}),10)
        self.assertEqual(sum(len(x['slots']) for x in items),11)
        self.assertFalse(any('times' in x for x in items))
if __name__=='__main__':unittest.main()
