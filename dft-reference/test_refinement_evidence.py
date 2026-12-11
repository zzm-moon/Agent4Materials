import copy
import unittest

from pair_evidence import compare_pair, input_signature
from qe_reference import make_input
from refinement_evidence import compare_refinement


class RefinementTests(unittest.TestCase):
    def setUp(self):
        structure = {"cell": [[8, 0, 0], [0, 8, 0], [0, 0, 8]], "positions": [[0, 0, 0], [2, 2, 2]], "labels": ["Ag", "Au"]}
        near = {"binary_sha256": "binary", "pseudopotentials": {}, "current_parser_sha256": "parser",
                "geometry": input_signature(make_input(structure, "near", "pbe", 3)),
                "parsed": {"accepted": True, "calculation_kind": "scf_single_point", "program_versions": ["7.3.1"],
                           "energy_convention": "F=E-TS", "energy_ev": -100, "max_force_ev_per_angstrom": .01}}
        far = copy.deepcopy(near)
        far["geometry"]["positions_angstrom"][1][0] = 3
        far["parsed"]["energy_ev"] = -99.98
        self.base = {"near": near, "far": far, "comparison": compare_pair(near, far)}
        self.refined = copy.deepcopy(self.base)
        for member in ("near", "far"):
            self.refined[member]["geometry"]["signature"]["namelists"]["system"].update(ecutwfc=80, ecutrho=640)
        self.refined["far"]["parsed"]["energy_ev"] += .001
        self.refined["comparison"] = compare_pair(self.refined["near"], self.refined["far"])

    def test_pass_is_local_sensitivity_not_full_convergence(self):
        result = compare_refinement(self.base, self.refined, "cutoff")
        self.assertTrue(result["comparison_valid"])
        self.assertTrue(result["within_tolerance"])
        self.assertAlmostEqual(result["observed_change_mev"], 1)
        self.assertFalse(result["fully_converged_reference"])

    def test_fail_preserved(self):
        self.refined["far"]["parsed"]["energy_ev"] += .010
        self.refined["comparison"] = compare_pair(self.refined["near"], self.refined["far"])
        result = compare_refinement(self.base, self.refined, "cutoff")
        self.assertTrue(result["comparison_valid"])
        self.assertFalse(result["within_tolerance"])

    def test_stale_derived_energy_rejected(self):
        self.refined["comparison"]["reference_delta_ev"] += .010
        result = compare_refinement(self.base, self.refined, "cutoff")
        self.assertFalse(result["comparison_valid"])
        self.assertIn("refined_stale_pair_comparison", result["rejection_reasons"])

    def test_nonfinite_tolerance_rejected(self):
        for tolerance in (float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                compare_refinement(self.base, self.refined, "cutoff", tolerance)

    def test_changed_geometry_rejected(self):
        self.refined["near"]["geometry"]["positions_angstrom"][0][0] += .01
        self.assertFalse(compare_refinement(self.base, self.refined, "cutoff")["comparison_valid"])

    def test_two_parameter_families_rejected(self):
        self.refined["near"]["geometry"]["signature"]["k_mesh"][0] = 4
        self.assertFalse(compare_refinement(self.base, self.refined, "cutoff")["comparison_valid"])

    def test_no_change_rejected(self):
        self.assertFalse(compare_refinement(self.base, self.base, "cutoff")["comparison_valid"])

    def test_k_shift_is_not_same_grid_refinement(self):
        refined = copy.deepcopy(self.base)
        for member in ("near", "far"):
            refined[member]["geometry"]["signature"]["k_mesh"] = [4, 4, 4, 1, 1, 1]
        self.assertFalse(compare_refinement(self.base, refined, "kmesh")["comparison_valid"])

    def test_accepted_k_refinement(self):
        refined = copy.deepcopy(self.base)
        for member in ("near", "far"):
            refined[member]["geometry"]["signature"]["k_mesh"] = [4, 4, 4, 0, 0, 0]
        self.assertTrue(compare_refinement(self.base, refined, "kmesh")["comparison_valid"])

    def test_unaccepted_pair_rejected(self):
        self.refined["comparison"]["accepted_pair"] = False
        self.assertFalse(compare_refinement(self.base, self.refined, "cutoff")["comparison_valid"])


if __name__ == "__main__":
    unittest.main()
