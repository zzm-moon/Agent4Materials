import copy
import pathlib
import unittest

from pair_evidence import compare_pair, input_signature
from qe_reference import make_input


class SignatureTests(unittest.TestCase):
    def setUp(self):
        structure = {"cell": [[8, 0, 0], [0, 8, 0], [0, 0, 8]], "positions": [[0, 0, 0], [2, 2, 2]], "labels": ["Ag", "Au"]}
        self.text = make_input(structure, "near", "pbe_d3zero_2body", 2)

    def test_generator_roundtrip(self):
        parsed = input_signature(self.text)
        self.assertEqual(parsed["signature"]["composition"], {"Ag": 1, "Au": 1})
        self.assertEqual(parsed["signature"]["k_mesh"], [2, 2, 2, 0, 0, 0])
        self.assertEqual(parsed["positions_angstrom"], [[0, 0, 0], [2, 2, 2]])

    def test_runtime_names_excluded(self):
        other = self.text.replace("prefix='near'", "prefix='far'").replace("max_seconds=105", "max_seconds=1650")
        self.assertEqual(input_signature(self.text)["signature"], input_signature(other)["signature"])

    def test_optional_stress_recorded_but_not_energy_method(self):
        original = input_signature(self.text)
        without = input_signature(self.text.replace("tstress=.true.", "tstress=.false."))
        self.assertEqual(original["signature"], without["signature"])
        self.assertNotEqual(original["output_controls"], without["output_controls"])

    def test_required_forces_remain_required(self):
        with self.assertRaises(ValueError):
            input_signature(self.text.replace("tprnfor=.true.", "tprnfor=.false."))

    def test_physical_settings_not_ignored(self):
        for old, new in (("ecutwfc=60", "ecutwfc=80"), ("degauss=0.02", "degauss=0.01"), ("2 2 2 0 0 0", "2 2 2 1 1 1"), ("lspinorb=.false.", "lspinorb=.true."), ("dftd3_threebody=.false.", "dftd3_threebody=.true.")):
            with self.subTest(old=old):
                self.assertNotEqual(input_signature(self.text)["signature"], input_signature(self.text.replace(old, new))["signature"])

    def test_no_implicit_required_parameters(self):
        with self.assertRaises(ValueError):
            input_signature(self.text.replace("lspinorb=.false.,", ""))

    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            input_signature(self.text.replace("ecutwfc=60", "ecutwfc=60, ecutwfc=80"))

    def test_unsupported_syntax(self):
        with self.assertRaises(ValueError):
            input_signature(self.text.replace("ecutwfc=60", "ecutwfc=something"))

    def test_initialization_is_not_a_pair(self):
        with self.assertRaises(ValueError):
            input_signature(self.text.replace("nstep=1", "nstep=0"))

    def test_wrong_units(self):
        with self.assertRaises(ValueError):
            input_signature(self.text.replace("CELL_PARAMETERS angstrom", "CELL_PARAMETERS bohr"))

    def test_missing_atom(self):
        with self.assertRaises(ValueError):
            input_signature(self.text.replace("Au 2 2 2\n", ""))

    def test_existing_exported_inputs(self):
        directory = pathlib.Path(__file__).resolve().parents[1] / "experiments/20261203_dft_reference/prepared_defect_inputs"
        for path in directory.glob("*/pw.in"):
            with self.subTest(path=path):
                parsed = input_signature(path.read_text(encoding="utf-8"))
                self.assertEqual(sum(parsed["signature"]["composition"].values()), 107)


class PairTests(unittest.TestCase):
    def setUp(self):
        structure = {"cell": [[8, 0, 0], [0, 8, 0], [0, 0, 8]], "positions": [[0, 0, 0], [2, 2, 2]], "labels": ["Ag", "Au"]}
        self.near = {
            "binary_sha256": "verified-binary", "pseudopotentials": {"Ag": "verified-Ag", "Au": "verified-Au"},
            "current_parser_sha256": "same-parser", "geometry": input_signature(make_input(structure, "near", "pbe", 2)),
            "parsed": {"accepted": True, "calculation_kind": "scf_single_point", "program_versions": ["7.3.1"],
                       "energy_convention": "F=E-TS", "energy_ev": -10000.0, "max_force_ev_per_angstrom": 0.1},
        }
        self.far = copy.deepcopy(self.near)
        self.far["geometry"]["positions_angstrom"][1][0] = 3
        self.far["parsed"]["energy_ev"] = -9999.98

    def test_sign_definition_and_no_accuracy_promotion(self):
        result = compare_pair(self.near, self.far, 0.01)
        self.assertTrue(result["accepted_pair"])
        self.assertAlmostEqual(result["reference_delta_ev"], 0.02)
        self.assertAlmostEqual(result["reference_minus_mlip_delta_ev"], 0.01)
        self.assertTrue(result["same_order_as_mlip"])
        self.assertFalse(result["numerically_converged_reference"])
        self.assertFalse(result["dft_relaxed_binding_energy"])

    def test_energy_offsets_cancel_within_reference(self):
        first = compare_pair(self.near, self.far)
        self.near["parsed"]["energy_ev"] += 1000
        self.far["parsed"]["energy_ev"] += 1000
        second = compare_pair(self.near, self.far)
        self.assertAlmostEqual(first["reference_delta_ev"], second["reference_delta_ev"])

    def test_failed_member_never_forms_pair(self):
        self.far["parsed"]["accepted"] = False
        result = compare_pair(self.near, self.far)
        self.assertFalse(result["accepted_pair"])
        self.assertIsNone(result["reference_delta_ev"])

    def test_initialization_never_forms_pair(self):
        self.far["parsed"]["calculation_kind"] = "initialization_only"
        self.assertFalse(compare_pair(self.near, self.far)["accepted_pair"])

    def test_identity_mismatch(self):
        for key in ("binary_sha256", "pseudopotentials", "current_parser_sha256"):
            far = copy.deepcopy(self.far)
            far[key] = "different"
            with self.subTest(key=key):
                self.assertFalse(compare_pair(self.near, far)["accepted_pair"])

    def test_mismatched_physics(self):
        self.far["geometry"]["signature"]["k_mesh"] = [3, 3, 3, 0, 0, 0]
        self.assertFalse(compare_pair(self.near, self.far)["accepted_pair"])

    def test_identical_geometry_is_rejected(self):
        self.assertFalse(compare_pair(self.near, self.near)["accepted_pair"])

    def test_stress_flag_cannot_create_a_distinct_geometry(self):
        other = copy.deepcopy(self.near)
        other["geometry"]["output_controls"]["stress_requested"] = False
        self.assertFalse(compare_pair(self.near, other)["accepted_pair"])

    def test_energy_decompositions_are_diagnostics_only(self):
        self.near["parsed"]["diagnostics"] = {"d3_energy_ev": -1.0, "internal_energy_ev": -9999.0}
        self.far["parsed"]["diagnostics"] = {"d3_energy_ev": -1.002, "internal_energy_ev": -9998.99}
        result = compare_pair(self.near, self.far)
        self.assertAlmostEqual(result["delta_d3_energy_ev"], -0.002)
        self.assertAlmostEqual(result["delta_internal_energy_ev"], 0.01)
        self.assertIsNone(result["delta_smearing_correction_ev"])
        self.assertAlmostEqual(result["reference_delta_ev"], 0.02)

    def test_internal_and_free_energy_cannot_mix(self):
        self.far["parsed"]["energy_convention"] = "internal E"
        self.assertFalse(compare_pair(self.near, self.far)["accepted_pair"])

    def test_nonfinite_outputs_rejected(self):
        for key in ("energy_ev", "max_force_ev_per_angstrom"):
            for invalid in (None, float("nan"), float("inf"), True, "invalid"):
                far = copy.deepcopy(self.far)
                far["parsed"][key] = invalid
                with self.subTest(key=key, invalid=invalid):
                    self.assertFalse(compare_pair(self.near, far)["accepted_pair"])

    def test_invalid_mlip_contrast_rejected(self):
        with self.assertRaises(ValueError):
            compare_pair(self.near, self.far, float("nan"))

    def test_negative_force_norm_rejected(self):
        self.far["parsed"]["max_force_ev_per_angstrom"] = -.01
        self.assertFalse(compare_pair(self.near, self.far)["accepted_pair"])


if __name__ == "__main__":
    unittest.main()
