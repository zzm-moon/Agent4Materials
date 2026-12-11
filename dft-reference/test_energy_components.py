import copy
import json
import pathlib
import unittest

from energy_components import decompose_pair
from pair_evidence import compare_pair


ROOT = pathlib.Path(__file__).resolve().parents[1] / "experiments/20261204_dft_sop"


class EnergyComponentTests(unittest.TestCase):
    def setUp(self):
        self.pair = json.loads((ROOT / "ag_pair_c60_k3.json").read_text(encoding="utf-8"))

    def refresh(self):
        self.pair["comparison"] = compare_pair(self.pair["near"], self.pair["far"], self.pair["comparison"]["mlip_delta_ev"])

    def test_real_pair_closes_and_keeps_execution_boundary(self):
        result = decompose_pair(self.pair)
        delta = result["differences_mev"]
        self.assertAlmostEqual(delta["total_f"], 52.2585149156, places=6)
        self.assertAlmostEqual(delta["d3"], 1.00614100644, places=6)
        self.assertAlmostEqual(delta["pbe_component_f"] + delta["d3"], delta["total_f"], places=5)
        self.assertFalse(result["separate_pbe_execution"])
        self.assertEqual(result["new_scf_calls"], 0)

    def test_missing_component_is_not_zero(self):
        for value in (None, "0", True, float("nan"), float("inf")):
            with self.subTest(value=value):
                modified = copy.deepcopy(self.pair)
                modified["near"]["parsed"]["diagnostics"]["d3_energy_ev"] = value
                with self.assertRaises((ValueError, TypeError)):
                    decompose_pair(modified)

    def test_inconsistent_printed_components_are_rejected(self):
        self.pair["near"]["parsed"]["diagnostics"]["internal_energy_ev"] += .001
        self.refresh()
        with self.assertRaises(ValueError):
            decompose_pair(self.pair)

    def test_stale_comparison_is_rejected(self):
        self.pair["comparison"]["reference_delta_ev"] = .001
        with self.assertRaises(ValueError):
            decompose_pair(self.pair)

    def test_different_damping_method_is_not_silently_supported(self):
        for member in ("near", "far"):
            self.pair[member]["geometry"]["signature"]["namelists"]["system"]["dftd3_version"] = 4
        self.refresh()
        with self.assertRaises(ValueError):
            decompose_pair(self.pair)


if __name__ == "__main__":
    unittest.main()
