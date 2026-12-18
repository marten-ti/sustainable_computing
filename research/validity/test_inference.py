import math
import unittest
from statistics import mean, stdev
from scipy.stats import t
from inference import adjacent, contrast, criteria, estimate, interval, summarize
from secondary import matched, payback


class ControlTests(unittest.TestCase):
    def test_intervals(self):
        x=[.03,.04,.05]
        lo,hi=interval(x,4)
        self.assertAlmostEqual(lo+hi,.08)
        self.assertAlmostEqual(t.cdf((hi-mean(x))*math.sqrt(3)/stdev(x),2),.99375)
        self.assertLess(lo,interval(x)[0])

    def test_strict_limits(self):
        self.assertFalse(criteria('lower',12,10,4,3.8,5)['qualified'])
        self.assertFalse(criteria('upper',12,10,6,5.5,7)['qualified'])
        self.assertTrue(criteria('upper',10,10,6.5,5.1,6.9)['qualified'])
        self.assertFalse(criteria('lower',12,10,3.49,3.1,4.2)['qualified'])

    def test_sample_floor(self):
        val={b:math.log1p(.04) for b in range(1,10)}
        result=estimate(val,'lower',10)
        self.assertTrue(result['inside'])
        self.assertFalse(result['qualified'])
        self.assertAlmostEqual(result['change_pct'],4.)

    def test_fixed_adjacency(self):
        self.assertEqual(adjacent({2:4,3:9,4:7,5:4,7:9,8:1}),{2:8,4:5})

    def test_missing_group_not_zero(self):
        groups=[dict(block=b,users=u,kind=kind,k=1,first='ref' if b%2 else 'cand',
                    log_ratio=.001*b+.01*u,log_direct=.001*b+.01*u,log_w=.001*b,
                    log_rate=-.01*u,eligible=b!=4)
                for b in range(1,13) for u in (1,3) for kind in ('lower','upper','sham','anchor')]
        primary,diagnostic,leave=summarize(groups)
        self.assertEqual([x['n'] for x in primary],[11,11,5]*4)
        self.assertEqual(len(leave),88)
        self.assertAlmostEqual(contrast(groups)['difference_log_pp'],2.)
        self.assertEqual(len(diagnostic),8)

    def test_mcnemar(self):
        x=matched({0:1,1:0,2:0,3:1,4:0},{0:1,1:1,2:1,3:0,4:1})
        self.assertEqual(x['exact_p'],.625)
        self.assertEqual(x['difference_pp'],40)
        self.assertEqual(matched({0:1},{0:1})['exact_p'],1.)

    def test_cost(self):
        self.assertEqual(payback(1000,.01,0,.5,1,.05), math.inf)
        self.assertAlmostEqual(payback(1000,.01,.5,.5,1,.05),8e6)


if __name__=='__main__':
    unittest.main()
