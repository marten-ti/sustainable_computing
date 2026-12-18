"""Synthetic branch tests. These fixtures never enter the measurement record."""
from pathlib import Path
import math
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'duration'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'validity'))
with patch.object(sys,'argv',['unit','/tmp']):
    from reliability import classify
    from schedule import requires_repeat


def example(x,y=None,audit=False,invalid=False):
    results={}
    pairs=[]
    for i,energy in enumerate((x,y),1):
        name='p'+str(i)
        valid=energy is not None
        row=dict(group=name,valid=valid,attempted=valid or (i==2 and invalid),audit=audit,condition='upper',
                 matched=1,seconds=30,first='ref' if i==1 else 'cand',complete=1,block=1,
                 power=0,rate=0,effect=math.log(energy/100) if valid else None,
                 meter=math.log(energy/100) if valid else None,package_j=200,wall_s=120)
        if valid:
            for role,value in [('ref',100),('cand',energy)]:
                results[name+'-'+role]=dict(checkouts=100,package_j=value,status='ok',
                    verified_arm='A' if role=='ref' else 'B')
        pairs.append(row)
    return classify(*pairs,results)


class Policy(unittest.TestCase):
    def test_strict_four(self):
        rows=[dict(id=x,role=x,arm='A') for x in ('cand','ref')]
        results={x:dict(status='ok',checkouts=100,package_j=v,verified_arm='A')
                 for x,v in [('ref',100),('cand',104)]}
        self.assertFalse(requires_repeat(rows,results))
        self.assertEqual(example(104)['alert'],0)
        results['cand']['package_j']=104.00001
        self.assertTrue(requires_repeat(rows,results))

    def test_strict_five(self):
        self.assertEqual(example(105,105)['alert'],0)
        self.assertEqual(example(105,105.001)['alert'],1)
        self.assertEqual(example(104.1,105.9)['alert'],0)

    def test_audit(self):
        r=example(103,108,True)
        self.assertEqual((r['full_alert'],r['alert']),(1,0))
        self.assertEqual((r['observed_package_j'],r['package_j']),(400,200))

    def test_missing(self):
        self.assertIsNone(example(107,invalid=True)['alert'])
        self.assertIsNone(example(None)['alert'])
        self.assertIsNone(example(104)['full_alert'])


if __name__=='__main__':
    unittest.main()
