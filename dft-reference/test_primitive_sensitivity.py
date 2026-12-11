import unittest

from primitive_sensitivity import analyze


class SensitivityTests(unittest.TestCase):
    def test_units_and_no_defect_promotion(self):
        rows = [
            {"task": "Ag_cut60_k12_sigma02", "atoms": 1, "energy_ev": -10, "pressure_kbar": 3},
            {"task": "Ag_cut60_k16_sigma02", "atoms": 1, "energy_ev": -10.01, "pressure_kbar": 5},
        ]
        result = analyze(rows)["contrasts"][0]
        self.assertAlmostEqual(result["delta_F_mev_per_atom"], -10)
        self.assertAlmostEqual(result["delta_pressure_gpa"], 0.2)
        self.assertFalse(result["defect_delta_convergence_test"])

    def test_missing_members_are_not_fabricated(self):
        self.assertEqual(analyze([])["contrasts"], [])

    def test_nonprimitive_rows_excluded(self):
        rows = [
            {"task": "Ag_cut60_k12_sigma02", "atoms": 31, "energy_ev": -10, "pressure_kbar": 3},
            {"task": "Ag_cut60_k16_sigma02", "atoms": 31, "energy_ev": -10.01, "pressure_kbar": 5},
        ]
        self.assertEqual(analyze(rows)["contrasts"], [])


if __name__ == "__main__":
    unittest.main()
