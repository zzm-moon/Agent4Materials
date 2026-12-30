import json
from pathlib import Path
import unittest
from analyze import analyze


class TestSavedEvidence(unittest.TestCase):
    def test_saved_matrix_preserves_both_grid_failures(self):
        folder=Path(__file__).resolve().parent
        matrix=json.loads((folder/"verified_matrix.json").read_text())
        result=analyze(matrix)
        self.assertAlmostEqual(result["pair_values_meV"]["P27"]["F_ev"],33.40211266186088)
        self.assertAlmostEqual(result["pair_values_meV"]["P28"]["F_ev"],32.15623938012868)
        self.assertFalse(result["edges"]["grid_at_sigma002"]["energy_pass"])
        self.assertFalse(result["edges"]["grid_at_sigma001"]["force_pass"])
        self.assertTrue(result["edges"]["smearing_at_k6"]["joint_pass"])
        self.assertTrue(result["edges"]["smearing_at_k7"]["joint_pass"])
        self.assertFalse(result["all_local_targets_passed"])
        self.assertFalse(result["model_accuracy_certified"])

    def test_worst_force_components_localized_not_silenced(self):
        matrix=json.loads((Path(__file__).resolve().parent/"verified_matrix.json").read_text())
        result=analyze(matrix)
        worst=result["edges"]["grid_at_sigma001"]["worst_components"]["near"]
        self.assertEqual([(item["atom_1based"],item["axis"]) for item in worst],[(31,"y"),(31,"z")])


if __name__=="__main__":
    unittest.main()
