from propose import *
import unittest
def peaks(frames,scores):
    return np.c_[np.asarray(frames)/100,np.broadcast_to(scores,(len(frames),))]
class Test(unittest.TestCase):
    def test_edge_and_support(self):
        B=peaks([20],.8)
        p=peaks([0,10,20,30,40],[.7,.8,.46,.8,.7])
        c,ev=propose(p,B,.6,.7)
        self.assertEqual((c['edge'],c['accept']),(2,1))
        self.assertEqual(sealed_arm(p,.6,ev)['J'].tolist(),[0,1,2,3,4])
        self.assertEqual(propose(p[:4],B,.6,.7)[0]['accept'],0)
        for i,b,reason in [(19,.7,'accept'),(21,.7,'accept'),(22,.9,'no_B'),(20,.69,'no_B')]:
            self.assertEqual(propose(p,peaks([i],b),.6,.7)[1][0]['reason'],reason)
        self.assertEqual(propose(p[[0,1,3,4]],B,.6,.7)[1][0]['reason'],'no_A')
        p[2,1]=.44
        self.assertEqual(propose(p,B,.6,.7)[1][0]['reason'],'low_A')
    def test_repeated(self):
        p=peaks([0,10,20,30,40,50,60,70],[.7,.7,.5,.7,.7,.5,.7,.7])
        _,ev=propose(p,peaks([20],.7),.6,.7)
        r=sealed_arm(p,.6,ev)
        self.assertEqual([len(r[k]) for k in 'AUJ'],[6,8,7])
        # Two adjacent gaps cannot supply exterior support for each other.
        p=peaks([0,10,20,30,40,50,60],[.7,.7,.5,.7,.5,.7,.7])
        self.assertEqual(propose(p,peaks([20,40],.8),.6,.7)[1],[])
    def test_rules(self):
        for q,reason in [([0,10,19,29],'span'),([0,4,16,22],'sides'),
                         ([0,8,26,37],'inconsistent'),([0,8,27,35],'not_double')]:
            self.assertEqual(propose(peaks(q,.8),peaks([],.8),.6,.6)[0][reason],1)
        pa=peaks([0,10,22,30,40],[.8,.8,.55,.8,.8])
        self.assertEqual(propose(pa,peaks([22],.8),.6,.7)[0]['off_mid'],1)
    def test_replay(self):
        inputs()
        for part in ('oof','valid'):
            verify(read(O6/(part+'-lock.json')))
            pack=read(W6/(part+'.json'))
            events={}
            for x in pack['events']:
                events.setdefault((x['job'],x['id'],x['slot']),[]).append(x)
            for z in read(O6/'plan.json')['jobs']:
                name=z['name']
                if (z['fold']==3)!=(part=='valid'):continue
                with np.load(a.RUN/(name+'.npz')) as aa,np.load(d.V/(name+'.npz')) as bb:
                    for r in pack['charts']:
                        if r['job']!=name:continue
                        s,k=r['id'],r['slot']
                        self.assertIn(r['group'],z['infer'])
                        self.assertNotIn(r['group'],z['train']+z['cal'])
                        c,e=propose(aa[s],bb[s+'_'+k],r['ta'],r['tb'])
                        self.assertEqual(sum(c.values()),r['anchors']-1)
                        self.assertEqual(c,{q:r[q] for q in GATES})
                        self.assertEqual([dict(**{u:r[u] for u in ('job','id','group','slot','fold','seed','part','ta','tb')},**o) for o in e],events.get((name,s,k),[]))
    def test_accounting(self):
        root=O6/'tables'
        allrows=rows(root/'by_chart.csv')
        self.assertEqual(len(allrows),6426)
        key=lambda r:(r['part'],r['seed'],r['id'],r['slot'],r['arm'])
        index={key(r):r for r in allrows}
        self.assertEqual(len(index),len(allrows))
        add=Counter(key(r) for r in rows(root/'additions.csv'))
        damage=rows(root/'damage.csv')
        loss=Counter(key(r) for r in damage if r['gap_loss']=='1')
        broken=Counter(key(r) for r in damage if r['delta']=='-1')
        extras=Counter()
        for r in damage:extras[key(r)]+=int(r['extra_after'])-int(r['extra_before'])
        for k,r in index.items():
            old=index[k[:-1]+('A',)]
            self.assertEqual(r['point_ap'],old['point_ap'])
            self.assertEqual(r['run_ap'],old['run_ap'])
            for field,out in [('inserts',add),('gap_loss',loss),('breaks',broken)]:
                self.assertEqual(int(r[field]),out[k])
            for field,out in [('predictions',add),('extras',extras)]:
                self.assertEqual(int(r[field])-int(old[field]),out[k])
            self.assertEqual(int(r['net']),int(r['passed'])-int(old['passed']))
            self.assertEqual(int(r['added'])-int(r['dropped']),int(r['hits'])-int(old['hits']))
        gate=read(O6/'gate.json');self.assertEqual(gate['accepted'],all(gate['tests'].values()))
if __name__=='__main__':unittest.main()
