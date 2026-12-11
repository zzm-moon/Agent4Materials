import unittest
from relax_evidence import parse_relax

class RelaxEvidenceTests(unittest.TestCase):
    def fixture(self,force='0.00010000'):
        return """Program PWSCF v.7.3.1
number of atoms/cell = 1
! total energy = -10.00000000 Ry
 estimated scf accuracy < 0.000000001 Ry
 convergence has been achieved in 5 iterations
 Forces acting on atoms (cartesian axes, Ry/au):

     atom 1 type 1 force = %s 0.00000000 0.00000000
 bfgs converged in 2 scf cycles and 1 bfgs steps
 End of BFGS Geometry Optimization
 Begin final coordinates
 ATOMIC_POSITIONS (angstrom)
Ag 0.001 0.0 0.0
 End final coordinates
 JOB DONE.
""" % force
    def test_converged_fixture(self):
        result=parse_relax(self.fixture(),0,['Ag'])
        self.assertTrue(result['accepted'],result)
        self.assertFalse(result['finite_size_converged'])
    def test_job_done_is_not_ionic_convergence(self):
        result=parse_relax(self.fixture().replace('bfgs converged in','bfgs stopped at'),0,['Ag'])
        self.assertFalse(result['accepted']);self.assertIsNone(result['final_energy_ev'])
    def test_force_norm_gate(self):
        self.assertFalse(parse_relax(self.fixture('0.01'),0,['Ag'])['accepted'])
    def test_timeout_keeps_only_diagnostic_energy(self):
        result=parse_relax(self.fixture(),124,['Ag'])
        self.assertFalse(result['accepted']);self.assertIsNone(result['final_energy_ev']);self.assertIsNotNone(result['last_observed_energy_ev'])
    def test_missing_coordinates(self):
        self.assertFalse(parse_relax(self.fixture().replace('Begin final coordinates','Missing coordinates'),0,['Ag'])['accepted'])
    def test_species_swap(self):
        self.assertFalse(parse_relax(self.fixture(),0,['Au'])['accepted'])
    def test_multiple_electronic_steps(self):
        text=self.fixture();a=text.index('! total energy');b=text.index(' bfgs converged');text=text[:b]+text[a:b]+text[b:]
        result=parse_relax(text,0,['Ag']);self.assertTrue(result['accepted'],result);self.assertEqual(len(result['scf_records']),2)
    def test_bad_electronic_accuracy(self):
        self.assertFalse(parse_relax(self.fixture().replace('0.000000001 Ry','0.1 Ry'),0,['Ag'])['accepted'])

if __name__=='__main__':unittest.main()
