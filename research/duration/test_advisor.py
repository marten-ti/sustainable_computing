import unittest

from advisor import advise, score


def pair(reverse=False, units=100, energy=104):
    return dict(valid=True, order='BA' if reverse else 'AB', context='v1', id='b' if reverse else 'a',
                ref_units=100, cand_units=units, ref_j=100, cand_j=energy)


def fixture():
    return [dict(group=level+str(i), seconds=d, condition=level,
                 effect_pct=6 if level=='high' else 4, wall_s_projected=d*2, package_j_projected=d*10)
            for d in (15, 30) for level in ('low', 'high') for i in range(10)]


class TestAdvisor(unittest.TestCase):
    def test_strict_boundaries(self):
        self.assertEqual(score([pair()])['result'], 'no_alert')
        self.assertEqual(score([pair(energy=105)])['result'], 'repeat')
        self.assertEqual(score([pair(energy=105), pair(True, energy=105)])['result'], 'no_alert')
        self.assertEqual(score([pair(energy=107), pair(True)])['result'], 'alert')

    def test_successful_units(self):
        self.assertEqual(score([pair(units=110)])['result'], 'no_alert')
        self.assertEqual(score([pair(units=90)])['order'], 'BA')

    def test_invalid_is_not_a_pass(self):
        for key, value in [('valid', False), ('ref_units', 0), ('cand_j', float('nan')), ('context','')]:
            with self.assertRaises(ValueError):
                score([{**pair(), key:value}])
        for key, value in [('order','AB'), ('context','v2'), ('id','a')]:
            with self.assertRaises(ValueError):
                score([pair(energy=108), {**pair(True), key:value}])

    def test_only_sustained(self):
        data = fixture()
        self.assertEqual(advise(data)['seconds'], 15)
        data[0]['effect_pct'] = 7
        self.assertEqual(advise(data)['seconds'], 30)
        data[0]['effect_pct'] = 4
        data[20]['effect_pct'] = 7
        self.assertIsNone(advise(data)['seconds'])

    def test_evidence_and_cost(self):
        for kwargs in [dict(max_joules=149), dict(minimum=11), dict(max_seconds=29), dict(bounds=True)]:
            self.assertEqual(advise(fixture(), **kwargs)['result'], 'abstain')
        self.assertEqual(advise(fixture(), max_seconds=31)['seconds'], 15)

    def test_matched_only(self):
        for bad in (fixture()[:-1], fixture()+fixture()[:1], []):
            with self.assertRaises(ValueError):
                advise(bad)


if __name__ == '__main__':
    unittest.main()
