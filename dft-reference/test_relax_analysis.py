import unittest
import numpy as np
from relax_pair_analysis import displacement
from relax_trajectory import evaluated_geometries

class RelaxAnalysisTests(unittest.TestCase):
    def test_periodic_boundary(self):
        d=displacement([[0,0,0]],[[7.9,0,0]],np.eye(3)*8)
        self.assertAlmostEqual(d['max_displacement_angstrom'],0.1)
    def test_reject_skew_cell(self):
        with self.assertRaises(ValueError):displacement([[0,0,0]],[[0,0,0]],[[8,1,0],[0,8,0],[0,0,8]])
    def test_trial_after_energy_not_evaluated(self):
        text='! total energy = -1 Ry\nATOMIC_POSITIONS (angstrom)\nAg 1 0 0\n! total energy = -2 Ry\nATOMIC_POSITIONS (angstrom)\nAg 2 0 0\n'
        initial={'labels':['Ag'],'positions_angstrom':[[0,0,0]]}
        records=[{'index':i,'energy_ev':-1-i,'max_force_norm_ev_per_angstrom':0.1,'complete_scf_force_record':True,'scf_accuracy_ry':1e-9} for i in range(2)]
        out=evaluated_geometries(text,initial,records)
        self.assertEqual(out[-1]['positions_angstrom'],[[1,0,0]])
        self.assertFalse(out[-1]['ionic_convergence_implied'])
    def test_missing_force_not_evaluated(self):
        initial={'labels':['Ag'],'positions_angstrom':[[0,0,0]]}
        records=[{'complete_scf_force_record':False}]
        self.assertEqual(evaluated_geometries('! total energy = -1 Ry\n',initial,records),[])
    def test_atom_swap_rejected(self):
        with self.assertRaises(ValueError):evaluated_geometries('ATOMIC_POSITIONS (angstrom)\nAu 1 0 0\n',{'labels':['Ag'],'positions_angstrom':[[0,0,0]]},[])

if __name__=='__main__':unittest.main()
