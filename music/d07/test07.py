import unittest
from collections import Counter
from run07 import O,W,O6,W6,read,rows,veto,verify,check,a,np,frames

class Regression(unittest.TestCase):
    def test_rule(self):
        self.assertFalse(veto(None,11,20))
        self.assertTrue(veto(1,11,20))
        self.assertTrue(veto(3,11,20))
        self.assertFalse(veto(4,11,20))
        self.assertFalse(veto(0,11,20))

    def test_original_anchors(self):
        check()
        for part in ('oof','valid'):
            verify(read(O/(part+'-lock.json')))
            old=[r for r in read(W6/(part+'.json'))['events'] if r['reason']=='accept']
            new=read(W/(part+'.json'))['events']
            self.assertEqual(len(new),len(old))
            cache={}
            for q,r in zip(new,old):
                self.assertEqual({k:q[k] for k in r},r)
                key=q['job'],q['id']
                if key not in cache:
                    with np.load(a.RUN/(key[0]+'.npz')) as aa:
                        p=aa[key[1]]
                        cache[key]=frames(p[p[:,1]>=q['ta']])
                arr=cache[key]
                back=arr[arr<=q['left']][-3:]
                self.assertEqual(q['x'],int(back[0]) if len(back)==3 else None)
                self.assertEqual(q['veto'],len(back)==3 and abs(np.diff(back,2)[0])<=1)

    def test_ledger(self):
        t=O/'tables'
        key=lambda r:tuple(str(r[k]) for k in 'part seed id slot frame'.split())
        add=rows(t/'additions.csv')
        for arm in ['J','P']:
            expected=Counter(key(q) for part in ('valid','oof') for q in read(W/(part+'.json'))['events']
                             if arm=='J' or not q['veto'])
            self.assertEqual(expected,Counter(key(r) for r in add if r['arm']==arm))
        rr=rows(t/'by_chart.csv')
        self.assertEqual(len(rr),6426)
        for part in ['oof','valid']:
            sub=[z for z in rows(t/'comparison.csv') if z['part']==part]
            for arm in ['J','P']:
                x=[r for r in rr if r['part']==part and r['arm']==arm]
                for col,fn in [('repairs',lambda r:r[arm]=='1'),('breaks',lambda r:r[arm]=='-1'),
                               ('net',lambda r:int(r[arm])),('gap_loss',lambda r:int(r[arm+'_gap']))]:
                    self.assertEqual(sum(int(r[col]) for r in x),sum(map(fn,sub)))
        gate=read(O/'gate.json')
        self.assertEqual(gate['accepted'],all(gate['tests'].values()))
        self.assertEqual(gate['primary']['contrast'],'P-A')

if __name__=='__main__':
    unittest.main()
