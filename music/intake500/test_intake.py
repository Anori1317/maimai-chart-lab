import unittest
from unittest.mock import patch
import intake as m
from intake import *

def packed_bytes(entries):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,value in entries:z.writestr(name,value)
    return data.getvalue()

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old=next(r for r in records(lib.OUT/'projects.csv') if r['batch']=='old' and r['slot6']=='1')
        cls.sid=cls.old['id']
        cls.folder=ROOT/cls.old['path']
        cls.levels={v['slot']:v['level'] for v in records(lib.OUT/'charts.csv') if v['id']==cls.sid}
        cls.ref=dict(cls.old,type=cls.old['format'],target='test',red=cls.levels['4'],
            purple=cls.levels['5'],white=cls.levels['6'],link='local-only')

    def test_exclusion(self):
        b=Batch()
        with patch('intake.folder_pair',side_effect=AssertionError) as spy:
            b.process(self.folder)
            self.assertEqual(b.rows[-1]['reason'],'stock')
            spy.assert_not_called()
        for i in b.blocked:
            for prefix in ['00','01']:
                with self.assertRaisesRegex(ValueError,'sealed'):b.gate(prefix+i)
        with self.assertRaisesRegex(ValueError,'unlisted'):b.gate('999999')
        with self.assertRaisesRegex(ValueError,'need-six'):b.gate('x')

    def test_zip(self):
        for name in ['../x','/x','C:x','a\\b','nul','a/./x','a//x','a/b/c','x.','a/..']:
            with self.assertRaises(ValueError):safe_name(name)
        link=zipfile.ZipInfo('file')
        link.external_attr=(stat.S_IFLNK|0o777)<<16
        for entries in [[('x',b'a'),('X',b'b')],[(link,b'x')],[('x',b'x'*100000)]]:
            with self.assertRaises(ValueError):archive(io.BytesIO(packed_bytes(entries)))
        with self.assertRaises(ValueError):archive(io.BytesIO(b'invalid'))
        with archive(io.BytesIO(packed_bytes([('maidata.txt',b'x')]))) as z:
            with self.assertRaises(ValueError):packed(z,self.sid)
        with archive(io.BytesIO(packed_bytes([('x',b'12345')]))) as z:
            with self.assertRaises(ValueError):fetch(z,z.infolist()[0],4)

    def test_wrong_id_before_audio(self):
        calls=[]
        def get(k):
            calls.append(k)
            return b'&shortid=999999'
        with self.assertRaisesRegex(ValueError,'id-mismatch'):check_pair(self.ref,get)
        self.assertEqual(calls,['maidata.txt'])

    def test_local_pair(self):
        # Authorized history sample only. Isolate all test receipts and copies.
        self.assertIn(self.sid,set(sum(lib.read(ROOT/lib.COHORT),[])))
        self.assertNotIn(self.sid[2:],Batch().blocked)
        raw=check_pair(self.ref,folder_pair(self.folder))
        self.assertEqual(sha(raw['track.mp3']),self.old['track_sha'])
        with tempfile.TemporaryDirectory() as d,patch.object(m,'STORE',Path(d)/'stage'):
            path=Path(d)
            adx=packed_bytes(raw.items())
            single=path/(self.sid+'.adx')
            single.write_bytes(adx)
            bundle=path/'batch.zip'
            bundle.write_bytes(packed_bytes([(single.name,adx)]))
            dirs=path/'folders.zip'
            dirs.write_bytes(packed_bytes([(self.sid+'/'+k,v) for k,v in raw.items()]))
            b=Batch()
            for p in (single,bundle,dirs,self.folder):
                b.process(p)
                self.assertEqual(b.rows[-1]['reason'],'stock')
            # In-memory test fixture, not the real catalogue or real staging area.
            b.stock.remove(self.sid[2:])
            b.approved[self.sid]=self.ref
            for p in (single,bundle,dirs,self.folder):
                b.process(p)
                self.assertEqual(b.rows[-1]['reason'],'identical-file')
            b.hashes.clear()
            b.process(bundle)
            self.assertEqual(b.rows[-1]['reason'],'near-audio',b.rows[-1])
            self.assertGreater(b.rows[-1]['similarity'],.999)
            b.vectors=[v for v in b.vectors if v[0]!=self.sid]
            b.process(dirs)
            self.assertEqual(b.rows[-1]['status'],'preflight-pass',b.rows[-1])
            self.assertFalse(m.STORE.exists())
            b.groups.clear()
            b.hashes.clear()
            b.vectors.pop()
            b.stage=True
            b.process(single)
            self.assertEqual(b.rows[-1]['status'],'staged-review',b.rows[-1])
            b.process(self.folder)
            self.assertEqual(b.rows[-1]['reason'],'repeat')
            receipt=lib.read(m.STORE/self.sid/'receipt.json')
            self.assertEqual(receipt['pcm_sha'],self.old['pcm'])
            b.groups.clear()
            b.load_stage()
            with self.assertRaisesRegex(ValueError,'repeat'):
                b.gate(self.sid)
            (m.STORE/self.sid/'maidata.txt').write_bytes(b'temporary test change')
            with self.assertRaisesRegex(ValueError,'staged-data-changed'):
                b.load_stage()
            self.assertEqual(sha(raw[PAIR[0]]),lib.sha(self.folder/PAIR[0]))

if __name__=='__main__':unittest.main()
