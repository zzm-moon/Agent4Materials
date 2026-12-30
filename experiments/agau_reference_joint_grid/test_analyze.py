"""Synthetic software fixtures only, not material data or experiments."""
import copy
import unittest
from analyze import analyze, CASES, EXPECTED_BINARY, EXPECTED_PSEUDOS, normalized_input


def fixture():
    matrix = {}
    for stage,(grid,sigma) in CASES.items():
        rows = {}
        for kind,energy in [("near",-100.),("far",-99.97)]:
            rows[kind] = dict(F_ev=energy,internal_E_ev=energy+.1,minus_TS_ev=-.1,
                              strict_scf_accuracy_ry=1e-11,forces_ev_A=[[0.,0.,0.] for _ in range(31)])
        matrix[stage] = dict(grid=grid,sigma_ry=sigma,mpi_ranks=16,binary_sha256=EXPECTED_BINARY,
                            pseudo_sha256=copy.deepcopy(EXPECTED_PSEUDOS),normalized_input_sha256={"near":"a","far":"b"},rows=rows)
    return matrix


class TestComparison(unittest.TestCase):
    def test_local_pass_is_not_accuracy(self):
        result=analyze(fixture())
        self.assertTrue(result["all_local_targets_passed"])
        self.assertFalse(result["numerically_converged_reference"])
        self.assertFalse(result["model_accuracy_certified"])
        self.assertEqual(result["independent_geometries_added"],0)

    def test_energy_failure_retained(self):
        data=fixture()
        for key in ("F_ev","internal_E_ev"):
            data["P28"]["rows"]["far"][key]+=.003
        result=analyze(data)
        self.assertFalse(result["all_local_targets_passed"])
        self.assertAlmostEqual(result["edges"]["smearing_at_k7"]["delta_F_change_meV"],3.)
        self.assertAlmostEqual(result["interaction_meV"],3.)

    def test_force_failure_retained(self):
        data=fixture();data["P27"]["rows"]["near"]["forces_ev_A"][4][2]=.006
        result=analyze(data)
        self.assertTrue(result["edges"]["smearing_at_k6"]["energy_pass"])
        self.assertFalse(result["edges"]["smearing_at_k6"]["force_pass"])

    def test_missing_corner(self):
        data=fixture();del data["P28"]
        with self.assertRaises(ValueError):analyze(data)

    def test_wrong_settings_or_identity(self):
        for key,value in [("grid",8),("sigma_ry",.03),("mpi_ranks",8),("binary_sha256","bad"),
                          ("pseudo_sha256",{}),("normalized_input_sha256",{"near":"changed","far":"b"})]:
            with self.subTest(key=key):
                data=fixture();data["P27"][key]=value
                with self.assertRaises(ValueError):analyze(data)

    def test_reject_bad_scalars(self):
        for key,value in [("F_ev",float("nan")),("internal_E_ev",None),("minus_TS_ev",True),
                          ("strict_scf_accuracy_ry",1e-9),("strict_scf_accuracy_ry",-1e-11),("internal_E_ev",0.)]:
            with self.subTest(key=key,value=value):
                data=fixture();data["P28"]["rows"]["near"][key]=value
                with self.assertRaises(ValueError):analyze(data)

    def test_reject_bad_force_arrays(self):
        for forces in [[],[[0.,0.] for _ in range(31)],[[0.,0.,float("inf")] for _ in range(31)]]:
            data=fixture();data["P28"]["rows"]["near"]["forces_ev_A"]=forces
            with self.assertRaises(ValueError):analyze(data)

    def test_missing_pair(self):
        data=fixture();del data["P27"]["rows"]["far"]
        with self.assertRaises(ValueError):analyze(data)

    def test_normalization_preserves_geometry_changes(self):
        left="max_seconds=1500 degauss=0.02\nAg 1.0 2.0 3.0\nK_POINTS automatic\n6 6 6 0 0 0"
        right=left.replace("1500","3000").replace("0.02","0.01").replace("6 6 6","7 7 7")
        self.assertEqual(normalized_input(left),normalized_input(right))
        self.assertNotEqual(normalized_input(left),normalized_input(right.replace("Ag 1.0","Ag 1.1")))

    def test_missing_sigma_field(self):
        with self.assertRaises(ValueError):normalized_input("max_seconds=100 K_POINTS automatic 6 6 6 0 0 0")


if __name__ == "__main__":
    unittest.main()
