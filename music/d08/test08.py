import unittest,sys,io,csv
import rank08 as r
from study import read,rows,O,W,by,plan,verify,count
import numpy as np

class Blind(unittest.TestCase):
    def test_geometry(self):
        z=np.zeros((20,176))
        z[10:12,90]=.6
        z[10,20]=z[10,19]=.6
        z[8,8]=1
        self.assertEqual(r.strongest(z,20),(.6,10,19))
        self.assertEqual(r.strongest(z,18),(1.,8,8))
        self.assertIsNone(r.strongest(z,26))
        self.assertEqual(r.strongest(z,22),(.6,10,19))

    def test_features(self):
        z={n:np.zeros((50,88)) for n in ['onset','onset2','frame','frame2']}
        z['onset'][10,0]=z['onset'][20,12]=z['onset2'][15,6]=.75
        z['frame2'][12:15,6]=.5
        for tag,sec in [('on',[]),('off',[.30])]:
            z[tag+'_onset']=np.array(sec)
            z[tag+'_slot']=np.array([2]*len(sec))
            z[tag+'_pitch']=np.array([27]*len(sec))
        e=dict(left=20,frame=30,right=40,score=.5,ta=.6,bscore=.7,tb=.6)
        q=r.evidence(dict(events=[e],start=4),z)[0]
        self.assertEqual((q['O'],q['C'],q['S'],q['lane']),(.75,.5,.5,2))
        self.assertEqual((q['on'],q['off'],q['suppressed']),(0,1,1))
        self.assertAlmostEqual(q['T'],.15*(.75*1.5-.5))
        z['onset2'][:]=0
        q=r.evidence(dict(events=[e],start=4),z)[0]
        self.assertEqual(q['T'],q['R'])

    def test_budget(self):
        e=[dict(id='x',slot='5',seed=seed,frame=f,R=0,T=f) for seed,f in [(1,3),(1,2),(1,1),(2,4)]]
        r.decide(e)
        self.assertEqual([x['frame'] for x in e if x['pick_R']],[1])
        self.assertEqual([x['frame'] for x in e if x['pick_T']],[3])
        self.assertEqual(count(e,1),2)
        self.assertEqual(count(e,0),4)

    def test_inputs(self):
        items=plan()
        self.assertEqual(len({x['group'] for x in items}),24)
        for x in items:
            self.assertTrue(x['budget']>0)
            for u in x['events']:
                self.assertEqual((u['id'],u['group'],u['part'],u['reason']),(x['id'],x['group'],'oof','accept'))
                self.assertTrue(0<=u['frame']-x['start']*100<1200)

class Final(unittest.TestCase):
    def test_predictions(self):
        verify(read(O/'prediction-lock.json'));verify(read(O/'cached.json'))
        ev=read(W/'ranking.json')
        self.assertEqual(ev,r.predict(plan()))
        for _,rr in by(ev,'id slot seed'):
            for arm in ['R','T']:
                self.assertEqual(sum(x['pick_'+arm] for x in rr),len(rr)//2)
        self.assertEqual(len(ev),119)
        self.assertEqual(sum(v['pick_T'] for v in ev),46)

    def test_full_rescore(self):
        import evaluate08 as ev
        tables,gate=ev.evaluate()
        self.assertEqual(read(O/'gate.json'),gate)
        for name,rr in tables.items():
            out=io.StringIO(newline='')
            w=csv.DictWriter(out,list(dict.fromkeys(k for row in rr for k in row)))
            w.writeheader();w.writerows(rr)
            self.assertEqual((O/'tables'/(name+'.csv')).read_bytes(),out.getvalue().encode('utf-8-sig'))
        cells=tables['cells']
        for (sid,slot,seed),rr in by(cells,'id slot seed'):
            arms={x['arm']:x for x in rr}
            self.assertEqual(set(arms),set(ev.ARMS))
            for arm,q in arms.items():
                self.assertEqual(q['matched']-arms['A']['matched'],q['net_hit'])
                self.assertEqual(q['net_run'],q['repairs']-q['breaks'])
                self.assertEqual(q['net_run'],q['passed']-arms['A']['passed'])
                self.assertEqual(q['gap_loss'],arms['A']['clean']-q['clean'])
                runs=[z for z in tables['affected'] if (z['id'],z['slot'],z['seed'],z['arm'])==(sid,slot,seed,arm)]
                self.assertEqual(q['extra'],sum(z['extra'] for z in runs))
                self.assertEqual(q['net_run'],sum(z['delta'] for z in runs))
        self.assertEqual(gate['expand'],all(gate['tests'].values()))
if __name__=='__main__':unittest.main()
