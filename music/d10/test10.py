from detect import *
from release import P
from probe import signals,assess
import unittest,base64,json,re,collections

class Test(unittest.TestCase):
    def test_bounded(self):
        z=[dict(f=f,src='test') for f in [0,1,2,3,4,5,6,1199,1200,-1]]
        self.assertEqual([[x['f'] for x in row] for row in merge(z)],[[0,1,2],[3,4,5],[6],[1199]])
        self.assertEqual(len(merge([dict(f=i) for i in range(10,130,4)])),30)
    def test_two_lanes(self):
        a=np.zeros((1000,88));a[201:203,1:4]=.28;a[201,4]=.32
        p=pitch(a,1)+pitch(a,2)
        self.assertEqual(len(p),5)
        self.assertEqual(len(merge(p)),1)
        self.assertFalse(mix(np.zeros(320000,dtype='f')))
    def test_probe(self):
        audio,ref=signals()
        q=read(O/'probe.json')
        self.assertEqual(q['reference'],ref)
        self.assertEqual(sha(W/'probe.npz'),q['sha'])
        self.assertEqual(hashlib.sha256(audio.tobytes()).hexdigest(),q['audio_sha'])
        with np.load(W/'probe.npz') as d:
            ev=pitch(d['onset'],1)+pitch(d['onset2'],2)+mix(audio)
        u=assess('P+M',ev)
        self.assertEqual(u,q['tests'][2]);self.assertEqual(u['unison'],1)
        self.assertEqual(u['retrigger'],6)
        self.assertEqual(u['unmatched'],[698]) # documented failure, preserve as a regression case
    def test_all(self):
        verify(read(O/'chart-lock.json'));verify(read(O/'release-lock.json'))
        data=read(O/'plan.json');verify(data['hashes'])
        text=(P/'起音试听.html').read_text('utf8')
        bundle=json.loads(re.search(r'const tracks=(.*);\n',text).group(1))
        self.assertEqual(len(bundle),10)
        for src,item in zip(data['items'],bundle):
            self.assertEqual(src['id'],item['id'])
            points,notes,events=detect(src,material(src))
            self.assertEqual(points,item['points'])
            self.assertEqual([n for n in notes if n['long']],item['long'])
            q=read(O/'evidence'/(src['id']+'.json'))
            self.assertEqual((points,notes,events),(q['points'],q['notes'],q['events']))
            groups=collections.defaultdict(list)
            for v in events:groups[v['tap']].append(v['f'])
            self.assertEqual(len(groups),len(points))
            for i,p in enumerate(points,1):
                times=groups[i]
                self.assertEqual(min(times),p['frame'])
                self.assertLessEqual(max(times)-min(times),2)
                self.assertEqual(len(times),p['count'])
            path=Path(item['path'])
            self.assertEqual(path,P/'charts'/src['project']/'maidata.txt')
            s=path.read_text('utf8')
            self.assertTrue('&first=2\n' in s and '&inote_5=(125){192}' in s)
            grid=s.split('(125){192}')[1].replace('\n','').split(',')
            self.assertEqual(len(grid),1201);self.assertEqual(grid[-1],'E')
            self.assertEqual([(i,int(k)) for i,k in enumerate(grid[:-1]) if k],
                              [(p['frame'],p['button']) for p in points])
            pcm=ff(['-protocol_whitelist','file','-f','mp3','-i',path.parent/'track.mp3','-ar','44100','-ac','2','-f','s16le','-'])
            self.assertEqual(pcm,base64.b64decode(item['pcm']))
if __name__=='__main__':unittest.main()
