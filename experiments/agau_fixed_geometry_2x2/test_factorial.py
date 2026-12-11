"""Synthetic algebra tests only; these are not additional material calculations."""
import copy
import unittest
from analyze_factorial import analyze


def fixture():
    runs={}
    for k,mesh,sigma in [('P14',3,.02),('P15',4,.02),('P16',3,.01),('P17',4,.01)]:
        runs[k]={'k_grid':mesh,'degauss_ry':sigma,'deltaF_ev':0.,'deltaE_ev':0.,'delta_minus_TS_ev':0.,'rows':{s:{'forces_ev_A':[[0.,0.,0.] for _ in range(31)]} for s in ('near','far')}}
    return {'status':'VERIFIED_LOCAL_SENSITIVITY','runs':runs}

class FactorialTest(unittest.TestCase):
    def test_zero(self):
        r=analyze(fixture());self.assertEqual(r['interaction_ev']['deltaF_ev'],0.);self.assertTrue(r['all_edges_below_force_reference'])
    def test_interaction_sign_and_atom_mapping(self):
        d=fixture();d['runs']['P17']['deltaF_ev']=.01;d['runs']['P17']['rows']['near']['forces_ev_A'][7][2]=-.02
        r=analyze(d);self.assertAlmostEqual(r['interaction_ev']['deltaF_ev'],.01)
        self.assertFalse(r['all_edges_below_force_reference']);self.assertFalse(r['all_edges_below_energy_reference'])
        self.assertEqual(r['edges'][1]['forces']['near']['largest_change_atom_1based'],8)
        self.assertEqual(r['edges'][1]['forces']['near']['largest_change_component'],'z')
    def test_partial_rejected(self):
        d=fixture();del d['runs']['P17']
        with self.assertRaises(ValueError):analyze(d)
    def test_wrong_mesh_rejected(self):
        d=fixture();d['runs']['P17']['k_grid']=3
        with self.assertRaises(ValueError):analyze(d)
    def test_nonfinite_rejected(self):
        d=fixture();d['runs']['P17']['rows']['far']['forces_ev_A'][0][0]=float('nan')
        with self.assertRaises(ValueError):analyze(d)
    def test_shape_rejected(self):
        d=fixture();d['runs']['P17']['rows']['near']['forces_ev_A'].pop()
        with self.assertRaises(ValueError):analyze(d)
if __name__=='__main__':unittest.main()
