import unittest
from inventory import *

class Checks(unittest.TestCase):
    def test_paths(self):
        for sid,name in [('011234','011234 alias'),('001234','001234 alias'),('011222','011222 ../path'),
                         ('011222','011223 wrong'),('011222','011222 x:shadow')]:
            with self.assertRaises(ValueError):
                safe(sid,name,OLD,{'1234'})
        self.assertEqual(safe('011222','011222 title',OLD,{'1234'}),OLD+'/011222 title')

    def test_duplicate(self):
        rng=np.random.default_rng(19)
        x=rng.normal(size=(600,8))
        y=np.pad(x,((10,0),(0,0)))
        n=1250
        v=vector(x,n)
        score,lag=similarity(v,vector(y*.43,n),n)
        self.assertAlmostEqual(score,1)
        self.assertEqual(lag,-500)
        self.assertLess(similarity(v,vector(rng.normal(size=x.shape),n),n)[0],.65)

    def test_alignment(self):
        rng=np.random.default_rng(419)
        t=1+np.cumsum(rng.uniform(.16,.45,150))
        x=np.zeros(int(16000*(t[-1]+1)),dtype='f')
        for s in t:
            i=round(s*16000)
            x[i:i+320]=rng.normal(0,.2,320)*np.exp(-np.arange(320)/65)
        f,_=signal(x)
        self.assertEqual(flags(alignment(t,f)),[])
        self.assertIn('offset',flags(alignment(t+.05,f)))
        self.assertIn('weak',flags(alignment(t,np.zeros_like(f))))
        self.assertIn('drift',flags(alignment(t+np.linspace(-.03,.03,len(t)),f)))
        self.assertIn('sparse',flags(alignment(t[:9],f)))

    def test_inventory(self):
        for path,h in read(OUT/'seal.json')['files'].items():
            self.assertEqual(sha(path),h)
        a=check()
        def load(name):
            with (OUT/(name+'.csv')).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
        charts,projects,songs,pairs=map(load,['charts','projects','songs','pairs'])
        self.assertEqual((len(charts),len(projects),len(songs),len(pairs)),(267,89,88,3916))
        self.assertEqual(sum(int(p['cross']) for p in pairs),34*55)
        self.assertFalse(any(p['cross']=='1' and p['evidence'] for p in pairs))
        self.assertEqual(len({p['pcm'] for p in projects}),88)
        self.assertEqual(len({p['track_sha'] for p in projects}),89)
        self.assertEqual(sum(q['status']=='ok' for q in charts),193)
        self.assertEqual(sum(int(s['all_three']) for s in songs),15)
        self.assertEqual(sum(int(s['red_purple']) for s in songs),88)
        group={p['id']:p['group'] for p in projects}
        self.assertEqual(group['000146'],group['010146'])
        self.assertTrue(all(group[q['id']]==q['group'] for q in charts))
        self.assertFalse(set(group)&set(read(SPLIT)['sealed']))
        self.assertTrue(all(q['policy']=='history_only' for q in projects if q['batch']=='old'))
        self.assertEqual({p['id'] for p in projects if p['batch']=='old'},set(sum(read(COHORT),[])))
        self.assertEqual(len(a['projects']),89)

    def test_reparse(self):
        a=check()
        fields,charts=parse(a)
        c={(q['id'],q['slot']):q for q in charts}
        for v in read('work/features/cases.json'):
            np.testing.assert_allclose(c[v['id'],v['slot']]['times'],v['times'],rtol=0,atol=1e-5)
        for p in read(NEW+'/manifest.json')['projects']:
            for q in p['charts']:
                if q['slot'] in [4,5,6]:
                    x=c[p['id'],q['slot']]
                    for key in ('end','first','last','points','branches','holds'):
                        self.assertAlmostEqual(x[key],q['stats'][key])
        for q in charts:
            if q['status']=='ok':
                self.assertEqual(len(q['times']),q['points'])
                self.assertTrue(np.all(np.diff(q['times'])>0))

if __name__=='__main__':unittest.main()
