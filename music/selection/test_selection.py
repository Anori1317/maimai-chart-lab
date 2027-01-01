import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
import experiment
import models

class SelectionTests(unittest.TestCase):
    def test_dp(self):
        models.test()

    def test_gap(self):
        ref=np.array([0.,.125,.25,.75])
        span=list(models.chains(ref,np.full(4,120.)))
        self.assertEqual(models.assess(ref,ref,span)[0]['triple_ok'],1)
        extra=np.sort(np.r_[ref,.5])
        self.assertEqual(models.assess(ref,extra,span)[0]['triple_ok'],0)

    def test_training(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,split in enumerate(('train','check')):
                (root/split).mkdir()
                z=np.random.default_rng(i).normal(0,.1,(3,64000)).astype('f')
                np.savez(root/split/'noise.npz',wave=z.sum(0),stems=z,level=13.,
                         clock=np.array([[0,120],[2000,150]]),times=np.arange(0,4,.25),group=split)
            for stem in (False,True):
                a,b=experiment.run(root,stem,epochs=1).values()
                self.assertEqual(a['n'],b['n'])
                self.assertEqual(a['ref'],16)
            (root/'train/copy.npz').write_bytes((root/'check/noise.npz').read_bytes())
            with self.assertRaises(ValueError):
                experiment.load_split(root,False)

if __name__=='__main__':
    unittest.main()
