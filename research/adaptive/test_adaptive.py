"""Small offline regression tests for arm order and complete-cost interpolation."""
import json
from pathlib import Path
import tempfile
import unittest

from analysis import Analysis
from package_trace import PackageTrace
import study


class AdaptiveTests(unittest.TestCase):
    def test_native_trace_uses_exact_bounds_and_rejects_gaps(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / 'trace.csv'
            trace.write_text('epoch,active_j,idle_j,package_j,segment\n'
                             '0,0,0,0,0\n5,10,5,15,0\n10,20,10,30,0\n'
                             '30,30,15,45,1\n35,40,20,60,1\n')
            t = PackageTrace(trace)
            self.assertAlmostEqual(t.energy(1, 9), 24)
            self.assertEqual(t.energy(0, 5), 15)
            self.assertAlmostEqual(t.energy(31, 33), 6)
            self.assertIsNone(t.energy(5, 35))
            self.assertIsNone(t.energy(-1, 5))

    def test_reverse_order_and_assigned_role(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / 'study'
            data.mkdir()
            g = '1-15s-x2-AB'
            study.write(data / 'test-plan.csv', [
                dict(id='t0001', block='1', seconds='15', pairs='2', comparison='AB', pair='1', role='cand', arm='B'),
                dict(id='t0002', block='1', seconds='15', pairs='2', comparison='AB', pair='1', role='ref', arm='A'),
                dict(id='t0003', block='1', seconds='15', pairs='2', comparison='AB', pair='2', role='ref', arm='A'),
                dict(id='t0004', block='1', seconds='15', pairs='2', comparison='AB', pair='2', role='cand', arm='B'),
            ])
            study.write(data / 'test-results.csv', [
                {'id': r['id'], 'verified_arm': r['arm'], 'status': 'ok', 'checkouts': 100,
                 'package_j': 102 if r['role'] == 'cand' else 100}
                for r in study.read(data / 'test-plan.csv')
            ])
            (data / 'journal.jsonl').write_text('\n'.join([
                json.dumps(dict(event='group_start', group=g, epoch=100, monotonic=45)),
                json.dumps(dict(event='group_end', group=g, epoch=200, monotonic=145)),
            ]))
            a = Analysis(root)
            a.test_analysis()
            result, = a.decisions
            self.assertAlmostEqual(result['effect_fraction'], .02)
            self.assertEqual(result['first_roles'], 'cand ref')
            self.assertEqual(result['alert'], 1)
            self.assertEqual(result['full_decision_s'], 100)
            self.assertIsNone(result['full_decision_package_j'])


if __name__ == '__main__':
    unittest.main()
