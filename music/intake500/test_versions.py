import unittest
from unittest.mock import patch
from version_view import *
from intake import safe_name

class EditionAudit(unittest.TestCase):
    def test_gate(self):
        sentinel=SEALED[0]
        self.assertTrue(barred('99'+sentinel[2:],'mock',{'title':'mock'},cat))
        self.assertTrue(barred('000000',cat[sentinel]['title'],{'title':'mock'},cat))
        with patch('versions.directory',side_effect=AssertionError('opened before gate')):
            with self.assertRaises(ValueError):
                read_pair(dict(id=sentinel,ref={},reason=''),{})
        with patch('zipfile.ZipFile.open',side_effect=AssertionError('payload during planning')):
            p=validate()
        self.assertEqual(3,sum(p['protected'].values()))
        self.assertFalse(any(s[2:]==k[2:] for s in p['items'] for k in SEALED))

    def test_paths(self):
        def check(path):
            q=zipfile.ZipInfo(path)
            q.file_size=q.compress_size=32
            return shape(q,'22 BUDDiES PLUS')
        good='22 BUDDiES PLUS/011673 IF:U/maidata.txt'
        self.assertEqual(check(good),('011673','IF:U','maidata.txt'))
        with self.assertRaises(ValueError):safe_name(good)
        for path in ('../'+good,good.replace('IF:U','../x'),good.replace('IF:U','x\\y'),
                     good.replace('maidata.txt','../track.mp3'),good+':x',good+'\0x'):
            with self.assertRaises(ValueError):check(path)
        b=Batch()
        self.assertEqual(b.gate('011673 IF_U')['group'],'G1673')

    def test_seal_and_grouping(self):
        for k,h in lib.read(FINAL/'seal.json')['files'].items():self.assertEqual(lib.sha(k),h,k)
        P=records(AUD/'projects.csv')
        self.assertEqual(len(P),369)
        idx={p['id']:p for p in P}
        for key in ('pcm','track_sha','group'):
            buckets=defaultdict(set)
            for r in P:buckets[r[key]].add(r['group'])
            self.assertTrue(all(len(z)==1 for z in buckets.values()))
        self.assertNotIn('011484',idx)
        self.assertFalse((DATA/'011484').exists())
        for a,b,same in [('011831','011832',False),('000521','011895',False),
                         ('001736','011736',True),('011820','011879',True)]:
            self.assertEqual(idx[a]['group']==idx[b]['group'],same)
            self.assertEqual(idx[a]['pcm']==idx[b]['pcm'],same)
        self.assertEqual(len({p['pcm'] for p in P}),366)
        with (AUD/'pairs.csv').open('rb') as f:self.assertEqual(sum(1 for _ in f)-1,len(P)*(len(P)-1)//2)
        self.assertEqual(len({x['id'] for x in records(FINAL/'items.csv')}),369)

    def test_milestones(self):
        self.assertEqual([int(x['groups']) for x in records(FINAL/'milestones.csv')],[88,100,250,366])
        self.assertEqual(lib.read(FINAL/'summary.json')['gap'],134)
        self.assertEqual(render().encode(),(OUT/'index.html').read_bytes())
        self.assertEqual(render().count('<article>'),48)
        for link in re.findall(r'href="([^"]+)"',render()):
            if not link.startswith('https://'):self.assertTrue((OUT/link).is_file())

if __name__=='__main__':unittest.main()
