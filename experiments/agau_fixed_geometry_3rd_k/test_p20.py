import copy,json,unittest
from pathlib import Path
from analyze_p20 import analyze

class MatrixTests(unittest.TestCase):
    def setUp(self):
        self.d=json.loads((Path(__file__).parent/'p20/four_corner_observations.json').read_text())
    def bad(self):
        with self.assertRaises((ValueError,KeyError,TypeError)):analyze(self.d)
    def test_verified_numeric_results(self):
        a=analyze(self.d)
        self.assertAlmostEqual(a['pair_values_meV']['P20']['delta_F_meV'],24.855560478,places=6)
        self.assertAlmostEqual(a['interaction_meV']['delta_F_meV'],13.514534949,places=6)
    def test_frozen_decisions(self):
        a=analyze(self.d);self.assertFalse(a['all_edges_joint_target_pass'])
        self.assertTrue(all(not x['energy_target_pass'] for x in a['edges'].values()))
        self.assertTrue(a['edges']['sigma001_to_sigma002_k5']['force_target_pass'])
        self.assertEqual(sum(x['force_target_pass'] for x in a['edges'].values()),1)
    def test_units(self):
        self.assertTrue(all(k.endswith('_meV') for p in analyze(self.d)['pair_values_meV'].values() for k in p))
    def test_missing_corner(self):del self.d['runs']['P15'];self.bad()
    def test_wrong_status(self):self.d['status']='RUNNING';self.bad()
    def test_wrong_mpi(self):self.d['runs']['P15']['mpi_ranks']=8;self.bad()
    def test_wrong_k(self):self.d['runs']['P20']['k_grid']=[4,4,4];self.bad()
    def test_wrong_sigma(self):self.d['runs']['P20']['degauss_ry']=.01;self.bad()
    def test_missing_geometry(self):del self.d['runs']['P20']['rows']['far'];self.bad()
    def test_rejected_scf(self):self.d['runs']['P20']['rows']['near']['accepted']=False;self.bad()
    def test_not_boolean_acceptance(self):self.d['runs']['P20']['rows']['near']['accepted']='true';self.bad()
    def test_returncode(self):self.d['runs']['P20']['rows']['near']['process_returncode']=1;self.bad()
    def test_job_not_done(self):self.d['runs']['P20']['rows']['near']['job_done']=False;self.bad()
    def test_unconverged(self):self.d['runs']['P20']['rows']['near']['scf_accuracy_ry']=1e-8;self.bad()
    def test_nan_energy(self):self.d['runs']['P20']['rows']['near']['F_ev']=float('nan');self.bad()
    def test_bool_energy(self):self.d['runs']['P20']['rows']['near']['F_ev']=True;self.bad()
    def test_wrong_force_shape(self):self.d['runs']['P20']['rows']['near']['forces_ev_A'].pop();self.bad()
    def test_nonfinite_force(self):self.d['runs']['P20']['rows']['near']['forces_ev_A'][0][0]=float('inf');self.bad()
    def test_force_string(self):self.d['runs']['P20']['rows']['near']['forces_ev_A'][0][0]='0';self.bad()
    def test_changed_energy_target(self):self.d['predeclared_targets']['deltaF_change_ev_target']=.01;self.bad()
    def test_changed_force_target(self):self.d['predeclared_targets']['max_force_component_change_ev_A_target']=.03;self.bad()
    def test_missing_identity(self):del self.d['verification']['same_ordered_geometries'];self.bad()
    def test_wrong_binary(self):self.d['runs']['P20']['binary_sha256']='different';self.bad()
    def test_wrong_pseudo(self):self.d['runs']['P15']['pseudo_sha256']['Au']='different';self.bad()
    def test_energy_convention(self):self.d['runs']['P20']['rows']['near']['minus_TS_ev']+=.01;self.bad()
    def test_no_input_mutation(self):
        before=copy.deepcopy(self.d);analyze(self.d);self.assertEqual(self.d,before)

if __name__=='__main__':unittest.main()
