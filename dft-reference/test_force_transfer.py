import copy
import json
import pathlib
import unittest

import numpy as np

from force_transfer import compare_forces, match_rows, verify_force_witness


class ForceTransferTests(unittest.TestCase):
    def test_reordered_rows_with_periodic_translation(self):
        mapping = match_rows([[1, 1, 1], [2, 2, 2]], ["Au", "Ag"], [[2, 2, 2], [9, 1, 1]], ["Ag", "Au"], np.eye(3) * 8)
        self.assertEqual(mapping, [1, 0])

    def test_species_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            match_rows([[1, 1, 1]], ["Au"], [[1, 1, 1]], ["Ag"], np.eye(3) * 8)

    def test_duplicate_positions_rejected(self):
        with self.assertRaises(ValueError):
            match_rows([[1, 1, 1], [1, 1, 1]], ["Ag", "Ag"], [[1, 1, 1], [1, 1, 1]], ["Ag", "Ag"], np.eye(3) * 8)

    def test_component_and_atomic_vector_rmse_are_not_confused(self):
        result = compare_forces([[0, 0, 0]], [[1, 1, 1]])
        self.assertEqual(result["component_rmse_ev_per_angstrom"], 1)
        self.assertAlmostEqual(result["rms_atomic_vector_difference_ev_per_angstrom"], 3 ** .5)

    def test_zero_force_difference_is_not_zero_dft_force(self):
        result = compare_forces([[1, 0, 0]], [[1, 0, 0]])
        self.assertEqual(result["component_rmse_ev_per_angstrom"], 0)
        self.assertTrue(result["geometry_warning_exceeded"])

    def test_text_or_boolean_forces_are_not_numeric_measurements(self):
        for values in ([["0", "0", "0"]], [[False, False, False]]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                compare_forces(values, [[0, 0, 0]])

    def test_public_witness_checks_mapping_and_source_forces(self):
        root = pathlib.Path(__file__).resolve().parents[1] / "experiments/20261204_dft_sop"
        pair = json.loads((root / "ag_pair_c60_k3.json").read_text(encoding="utf-8"))
        result = json.loads((root / "force_transfer_near.json").read_text(encoding="utf-8"))
        current = verify_force_witness(result, pair["near"]["geometry"])
        self.assertAlmostEqual(current["component_rmse_ev_per_angstrom"], result["component_rmse_ev_per_angstrom"])
        for change in ("mapping", "force", "position", "identity"):
            modified = copy.deepcopy(result)
            if change == "mapping":
                modified["dft_to_mlip_atom_indices"][0], modified["dft_to_mlip_atom_indices"][1] = modified["dft_to_mlip_atom_indices"][1], modified["dft_to_mlip_atom_indices"][0]
            elif change == "force":
                modified["mlip_witness"]["forces_ev_per_angstrom"][0][0] += .001
            elif change == "position":
                modified["mlip_witness"]["positions_angstrom"][0][0] += .1
            else:
                modified["mlip_witness"]["source_npz_sha256"] = "0" * 64
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_force_witness(modified, pair["near"]["geometry"])


if __name__ == "__main__":
    unittest.main()
