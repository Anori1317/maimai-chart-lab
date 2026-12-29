import unittest
from unittest.mock import patch
from buddies_release import *
class BatchTests(unittest.TestCase):
    def test_gate(self):
        with patch.object(zipfile.ZipFile,'open',side_effect=AssertionError('payload in directory phase')):
            pl=check_plan()
        self.assertEqual(pl['blocked'],1)
        self.assertTrue(all(s[2:]!=k[2:] for s in pl['items'] for k in SEALED))
        with patch('buddies.directory',side_effect=AssertionError('opened blocked archive member')):
            with self.assertRaises(ValueError):
                read_pair(dict(id=SEALED[0],ref={'id':SEALED[0]},folder='test',reason=''),{})
            for x in pl['items'].values():
                if x['reason']:
                    with self.assertRaises(ValueError):read_pair(x,{})
    def test_candidates(self):
        pl=lib.read(PLAN)
        rows=records(FINAL/'dx63.csv')
        self.assertEqual([r['id'] for r in rows],pl['expected'])
        self.assertEqual(len(rows),63)
        self.assertTrue(all(x['type']=='DX' and x['replay']=='match' and x['status']=='accepted' for x in rows))
        self.assertEqual([len(x['ids']) for x in pl['batches']],[32,31,1])
        for x in pl['batches']:
            self.assertLessEqual(x['bytes'],256*M)
            self.assertEqual(x['bytes'],sum(pl['items'][s]['sig'][k][0] for s in x['ids'] for k in PAIR))
    def test_counts(self):
        rows=records(AUD/'projects.csv')
        self.assertEqual(len({x['pcm'] for x in rows}),430)
        self.assertEqual(len({x['group'] for x in rows if x['format']=='DX'}),407)
        self.assertEqual(sum(int(x['slot6']) for x in rows),32)
        self.assertEqual([x['id'] for x in rows if x['format']=='SD' and x['batch']=='buddies'],['001103'])
        self.assertEqual(Counter(x['kind'] for x in records(FINAL/'coverage.csv')),dict(DX=405,SD=23,both=2))
        self.assertEqual(sum(x['status']=='ok' for x in records(AUD/'charts.csv')),898)
    def test_inherited_lock(self):
        verify()
if __name__=='__main__':unittest.main()
