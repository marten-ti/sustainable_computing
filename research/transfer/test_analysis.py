"""Policy boundary and missingness tests. No host access."""
import math
import unittest
import sys
from unittest.mock import patch
with patch.object(sys, 'argv', ['analysis.py', '.']):
    from analysis import decision


def pair(change=None):
    return {'j_per_checkout':math.log1p(change) if change is not None else None,
            'valid':int(change is not None),'wall_s':100,'package_j':3500}


class DecisionTests(unittest.TestCase):
    def test_strict_boundaries(self):
        self.assertEqual(decision(pair(.04),pair(.20),'conditional')['repeat'],0)
        self.assertEqual(decision(pair(.05),pair(.05),'conditional')['alert'],0)
        self.assertEqual(decision(pair(.05),pair(.06),'conditional')['alert'],1)

    def test_geometric_mean(self):
        x=decision(pair(.1),pair(.001),'always')
        self.assertEqual(x['alert'],0)
        self.assertAlmostEqual(math.exp(x['log_effect']),math.sqrt(1.1*1.001))

    def test_invalid_second(self):
        self.assertEqual(decision(pair(.038),pair(),'conditional')['valid'],1)
        self.assertEqual(decision(pair(.042),pair(),'conditional')['valid'],0)
        self.assertEqual(decision(pair(.038),pair(),'always')['valid'],0)

    def test_missing_first(self):
        for p in ('single','conditional','always'):
            x=decision(pair(),pair(.1),p)
            self.assertIsNone(x['alert'])
            self.assertEqual(x['package_j'],7000 if p=='always' else 3500)

    def test_cost(self):
        x=decision(pair(.06),pair(.035),'conditional')
        self.assertEqual((x['wall_s'],x['package_j'],x['alert']),(200,7000,0))


if __name__=='__main__':
    unittest.main()
