from pairs16 import *
import fixtures, rhythm, unittest
def decode(f,slot):
    s=f.read_text(encoding='utf-8-sig')
    check('&first=2\n' in s,'first')
    b=s.split(f'&inote_{slot}=')[1].split('&')[0].strip()
    check(b.startswith('(250){192}\n') and b.endswith(',\nE'),'clock')
    cells=b.split('\n',1)[1].replace('\n','')[:-2].split(',')
    check(len(cells)==2400,'duration')
    return [(k*5,int(c)) for k,c in enumerate(cells) if c]
class D16(unittest.TestCase):
    def test_locks(self):
        for name in ['engine-lock','infer-lock','cached','cache-lock','rhythm-lock','events-lock','chart-lock','pair-lock']:
            verify(read(O/(name+'.json')))
        if (O/'delivery-lock.json').exists():verify(read(O/'delivery-lock.json'))
    def test_known(self):
        cases=fixtures.apply()
        self.assertEqual(cases,read(O/'fixtures.json'))
        for k,case in zip(rhythm.GRIDS,cases):
            self.assertEqual(case['grids'],[k]);self.assertLess(case['after'],case['before'])
        p={x['name']:x for x in cases}
        self.assertEqual(p['swing']['moved'],0)
        self.assertEqual(p['switch']['grids'],[8,12])
        self.assertEqual(p['offgrid']['rows'][4]['Q'],930)
        self.assertEqual(p['phase_change']['weak'],[0,1,2])
        self.assertTrue(all(q['A']==q['Q'] for q in p['phase_change']['rows'][:24]))
    def test_cascade(self):
        # A=100,130,160; Q=115,150,160. First pair is initially clear.
        q=rhythm.protect([dict(A=a,Q=b) for a,b in [(100,115),(130,150),(160,160)]],1000)
        self.assertEqual([x['delta'] for x in q],[0,0,0])
        self.assertEqual([x['reason'] for x in q[:2]],['collision']*2)
        self.assertEqual(rhythm.protect([dict(A=990,Q=1000)],1000)[0]['Q'],990)
        self.assertRaises(ValueError,rhythm.segment,[1,30],{})
    def test_absent(self):
        times=[80,330,580,830]
        z,g=rhythm.segment(times,rhythm.estimate([],120))
        self.assertEqual([q['Q'] for q in z],times);self.assertFalse(g)
    def test_real(self):
        items=plan();summary=read(O/'summary.json');index=rows(O/'pairs.csv')
        self.assertEqual(len(items),6)
        self.assertEqual(len(index),6)
        for x,s,pr in zip(items,summary,index):
            i=x['id'];r=produce(x)
            self.assertEqual(r,read(O/'evidence'/(i+'.json')))
            self.assertEqual(report(x,r),s)
            pts=r['points']
            self.assertEqual(len(pts),int(pr['n']))
            self.assertEqual([p['button'] for p in pts],[j%8+1 for j in range(len(pts))])
            self.assertTrue(all(p['A']==p['T']==p['ms']+10*p['move'] and abs(p['delta'])<=24 for p in pts))
            self.assertTrue(all(n['end']-n['begin']>=.4-1e-9 for n in r['long']))
            folder=BASE/'charts'/pr['project']
            for slot,arm in enumerate('AQ',5):
                solo=DEST/'charts'/f'D16-{i}-{arm}'
                arr=[(p[arm],p['button']) for p in pts]
                self.assertEqual(arr,decode(solo/'maidata.txt',5))
                self.assertEqual(arr,decode(folder/'maidata.txt',slot))
                self.assertTrue(all(b[0]-a[0]>=30 for a,b in zip(arr,arr[1:])))
                self.assertEqual(sha(solo/'track.mp3'),sha(folder/'track.mp3'))
        for r in rows(O/'projects.csv'):
            self.assertTrue(all(abs(float(r[k]))<1e-6 for k in ['error_ms','head_ms','mid_ms','end_ms']))
            self.assertGreater(float(r['min_corr']),.90)
def report_all():
    pts=rows(O/'points.csv')
    charts=rows(O/'projects.csv')
    stems=[read(W/(k+'-stems.json')) for k in IDS]
    changes=[int(p['delta']) for p in pts]
    data=dict(n=len(pts),moved=sum(bool(d) for d in changes),early=sum(d<0 for d in changes),late=sum(d>0 for d in changes),
              first=sum(int(p['move']) for p in pts),hold=sum(r['long'] for r in read(O/'summary.json')),
              stacks=Counter(str(d) for d in changes),reason=Counter(p['reason'] for p in pts),
              grids=Counter(p['grid'] for p in pts if p['reason'] in ['already','moved']),src=Counter(p['src'] for p in pts),
              abs_mean=float(np.mean(np.abs(changes))),abs_moved=float(np.mean([abs(d) for d in changes if d])),
              max_error=max(float(r['error_ms']) for r in charts),min_corr=min(float(r['min_corr']) for r in charts),
              stem_total=sum(s['elapsed'] for s in stems),stem_min=min(s['min_free'] for s in stems))
    write(O/'verification.json',data);print(data)
if __name__=='__main__':
    r=unittest.main(exit=False)
    if not r.result.wasSuccessful():sys.exit(1)
    report_all()
