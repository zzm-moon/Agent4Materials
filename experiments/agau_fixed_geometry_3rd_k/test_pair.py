"""Synthetic software tests only: fixtures are NOT calculated materials results."""
import copy,unittest
from analyze_pair import analyze

def fixture():
    row={'accepted':True,'strict_1e_minus_10_ry':True,'F_ev':-10.,'E_internal_ev':-9.9,'minus_TS_ev':-.1,'forces_ev_A':[[0.,0.,0.] for _ in range(31)]}
    rows={'near':copy.deepcopy(row),'far':copy.deepcopy(row)}; rows['far']['F_ev']+=.05; rows['far']['E_internal_ev']+=.05
    return {'status':'P18_TWO_SCF_ACCEPTED','job_id':'SYNTHETIC','mpi_ranks':16,'frozen_targets':{'deltaF_change_ev_target':.002,'max_force_component_change_ev_A_target':.005},'parent':{'cpus':16,'k_grid':4,'degauss_ry':.01,'deltaF_ev':.05,'deltaE_ev':.05,'delta_minus_TS_ev':0.,'rows':copy.deepcopy(rows)},'rows':rows}

class TestPair(unittest.TestCase):
    def test_identical_pass(self): self.assertTrue(analyze(fixture())['local_sensitivity_pass'])
    def test_energy_failure(self):
        d=fixture();d['rows']['far']['F_ev']+=.003;self.assertFalse(analyze(d)['energy_target_pass'])
    def test_force_failure(self):
        d=fixture();d['rows']['near']['forces_ev_A'][2][1]=.006;r=analyze(d);self.assertFalse(r['force_target_pass']);self.assertEqual(r['force_changes']['near']['atom_1based'],3)
    def test_partial_cannot_pass(self):
        d=fixture();d['status']='P18_INCOMPLETE_NO_PAIR_ENERGY';d['rows']['far']={'accepted':False};r=analyze(d);self.assertIsNone(r['deltaF_ev']);self.assertIsNone(r['local_sensitivity_pass'])
    def test_failed_energy_leak_rejected(self):
        d=fixture();d['status']='P18_INCOMPLETE_NO_PAIR_ENERGY';d['rows']['far']['accepted']=False
        with self.assertRaises(ValueError): analyze(d)
    def test_false_complete_rejected(self):
        d=fixture();d['rows']['far']={'accepted':False}
        with self.assertRaises(ValueError): analyze(d)
    def test_shape_rejected(self):
        d=fixture();d['rows']['near']['forces_ev_A'].pop()
        with self.assertRaises(ValueError): analyze(d)
    def test_nan_rejected(self):
        d=fixture();d['rows']['near']['F_ev']=float('nan')
        with self.assertRaises(ValueError): analyze(d)
    def test_threshold_change_rejected(self):
        d=fixture();d['frozen_targets']['deltaF_change_ev_target']=.1
        with self.assertRaises(ValueError): analyze(d)
    def test_mpi_mismatch_rejected(self):
        d=fixture();d['parent']['cpus']=8
        with self.assertRaises(ValueError): analyze(d)
    def test_strict_scf_required(self):
        d=fixture();d['rows']['near']['strict_1e_minus_10_ry']=False
        with self.assertRaises(ValueError): analyze(d)

if __name__=='__main__': unittest.main()
