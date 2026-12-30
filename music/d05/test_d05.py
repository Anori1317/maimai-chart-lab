import unittest
from collections import Counter
from measure import *
from tables import collect,compare,by,macro

class Diagnosis(unittest.TestCase):
    def test_ties_and_independent_budgets(self):
        p=np.c_[np.arange(4),[.8,.7,.5,.4]]
        q=np.c_[np.arange(4),[.52,.52,.52,.4]]
        d=selections(p,q,.60,.50)
        self.assertEqual(list(d['F']),[])
        self.assertEqual(list(d['B']),[0,1,2])
        self.assertEqual(list(d['K']),[0,1])
        self.assertEqual(list(d['R']),[0,1,2])
    def test_m7(self):
        rng=np.random.default_rng(44)
        for i in range(20):
            t=np.cumsum(rng.choice([.04,.0625,.125,.25],250))
            p=np.unique(np.r_[t[rng.random(len(t))>.1],rng.uniform(.5,9,80)])
            rs=np.array(list(groups.runs(t)),int).reshape(-1,2)
            a0,h=groups.assign(t,p)
            f=flags(t,p,a0,rs)
            n,_,_,c,e,z,w=groups.assess(t,p,a0)
            self.assertEqual([w,z,c,e],list(f.sum(0)[[0,1,3,4]]))
            self.assertGreaterEqual(upper(t,p,rs),w)
    def test_reference_labels(self):
        a0={'4':np.array([0.,.03,.4,.8]),'5':np.array([.015,.4,.62]),'6':np.array([.4,.8])}
        sets=sharing(a0,'4')
        self.assertEqual(sets['5'][0].tolist(),[True,False,True,False])
        self.assertEqual(sets['5'][1].tolist(),[.62])
        self.assertEqual(np.logical_or.reduce([x[0] for x in sets.values()]).sum(),3)
    def test_split_and_inference(self):
        verify(read(O/'prediction-lock.json'))
        schedule,j,l=locked()
        self.assertEqual(read(O/'plan.json'),dict(jobs=schedule,files=l))
        info=a.getdata(j)
        for seed in a.SEEDS:
            tr=[z for z in schedule if z['seed']==seed]
            self.assertEqual(Counter(s for z in tr[:3] for s in z['infer']),Counter(tr[3]['train']))
            for z in tr:
                self.assertEqual(set(z['cal'])&set(z['infer']),set(z['cal']) if z['fold']==3 else set())
                with np.load(V/(z['name']+'.npz')) as data:
                    self.assertEqual(set(data.files),{s+'_'+k for s,r in info.items() if r['group'] in z['infer'] for k in r['labels']})
    def test_accounting(self):
        data,gaps,pairs,cost=collect()
        self.assertEqual(len(data),19530)
        self.assertEqual(len(cost),12)
        idx={(r['id'],r['slot'],r['seed'],r['part'],r['arm']):r for r in data}
        self.assertEqual(len(idx),len(data))
        for key,x in idx.items():
            base=idx[key[:-1]+('A',)]
            self.assertEqual(x['runs'],sum(x[k] for k in ('miss_candidate','miss_selection','inside','after','passed')))
            self.assertEqual(x['net'],x['passed']-base['passed'])
            self.assertEqual(x['gap_recovery']-x['gap_loss'],x['clean']-base['clean'])
            self.assertEqual(x['shared_hit']+x['only_hit'],x['hits'])
            self.assertEqual(x['predictions'],x['hits']+x['fp'])
            self.assertEqual(x['hits']-base['hits'],x['added']-x['dropped'])
            if x['arm'] in ['K','R']:
                target='A' if x['arm']=='K' else 'B'
                self.assertEqual(x['short'],0)
                self.assertEqual(x['predictions'],idx[key[:-1]+(target,)]['predictions'])
        for row in rows(a.OUT/'tables/by_seed.csv'):
            if row['leaves']!='15' or row['size']!='285':continue
            sub=[r for r in data if r['arm']=='A' and r['part']==row['part'] and str(r['seed'])==row['seed'] and row['slot'] in ('all',r['slot'])]
            val=macro(sub)
            for k in ('point_ap','f1','pass_rate','run_ap','gap_error','predictions','extras','passed','runs'):
                self.assertAlmostEqual(val[k],float(row[k]),places=11)
    def test_gate(self):
        rows1=rows(O/'tables/by_seed.csv')
        q=[x for x in rows1 if x['part']=='valid' and x['slot']=='all']
        base=[x for x in q if x['arm']=='A']
        cand=[x for x in q if x['arm']=='B']
        def delta(k):return sum(float(r[k]) for r in cand)-sum(float(r[k]) for r in base)
        gate=read(O/'gate.json')
        self.assertEqual(gate['tests'],dict(positive_net=delta('passed')>0,lower_positive=gate['primary']['lo']>0,
             f1_nondecreasing=delta('f1')>=0,extras_nonincreasing=delta('extras')<=0,preserve_all=delta('gap_loss')==0))
        self.assertEqual(gate['accepted'],all(gate['tests'].values()))
if __name__=='__main__':unittest.main()
