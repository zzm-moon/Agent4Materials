import unittest
import test_relax_evidence as fixtures
from relax_evidence import parse_relax

class NativeForceTests(unittest.TestCase):
    def text(self,components):
        return fixtures.RelaxEvidenceTests().fixture('0.00009000').replace('0.00009000 0.00000000 0.00000000',components)+'\n force convergence thresh. = 1.0E-04\n'
    def test_diagonal_vector_is_not_component(self):
        r=parse_relax(self.text('0.00009000 0.00009000 0.00000000'),0,['Ag'])
        self.assertTrue(r['accepted'],r)
        self.assertTrue(r['qe_force_threshold_satisfied'])
        self.assertGreater(r['scf_records'][-1]['max_force_norm_ry_bohr'],r['force_threshold_ry_bohr'])
    def test_component_violation(self):
        r=parse_relax(self.text('0.00011000 0 0'),0,['Ag'])
        self.assertFalse(r['accepted']);self.assertFalse(r['qe_force_threshold_satisfied'])
    def test_no_threshold_is_unknown(self):
        r=parse_relax(fixtures.RelaxEvidenceTests().fixture(),0,['Ag'])
        self.assertIsNone(r['qe_force_threshold_satisfied'])
    def test_generic_gate_still_applies(self):
        r=parse_relax(self.text('0.00009000 0.00009000 0'),0,['Ag'],force_norm_limit=0.001)
        self.assertFalse(r['accepted']);self.assertTrue(r['qe_force_threshold_satisfied'])
    def test_failed_scf_not_rescued(self):
        r=parse_relax(self.text('0 0 0'),124,['Ag'])
        self.assertFalse(r['accepted']);self.assertIsNone(r['final_energy_ev'])
if __name__=='__main__':unittest.main()
