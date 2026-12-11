import copy
import unittest

from stress_diagnostics import parse_stress_witness


EXCERPT = """          total   stress  (Ry/bohr**3)                   (kbar)     P=        3.10
   0.00002110   0.00000000   0.00000000            3.10        0.00        0.00
   0.00000000   0.00002110   0.00000000            0.00        3.10        0.00
   0.00000000   0.00000000   0.00002110            0.00        0.00        3.10

     DFT-D   stress (kbar)    -56.64     -0.00     -0.00
                               -0.00    -56.64     -0.00
                               -0.00     -0.00    -56.64"""


class StressDiagnosticsTests(unittest.TestCase):
    def test_printed_real_excerpt_units_and_sign(self):
        result = parse_stress_witness(EXCERPT)
        self.assertEqual(result["total_pressure_gpa"], .31)
        self.assertAlmostEqual(result["d3_pressure_gpa"], -5.664)

    def test_missing_component_and_duplicated_log_are_rejected(self):
        for text in (EXCERPT.split("DFT-D")[0], EXCERPT + "\n" + EXCERPT):
            with self.subTest(text=text[:20]), self.assertRaises(ValueError):
                parse_stress_witness(text)

    def test_pressure_trace_must_agree(self):
        with self.assertRaises(ValueError):
            parse_stress_witness(EXCERPT.replace("P=        3.10", "P=        4.10"))

    def test_malformed_matrix_cannot_supply_partial_stress(self):
        for text in (EXCERPT.rsplit("-56.64", 1)[0], EXCERPT.replace("-56.64", "NaN", 1)):
            with self.subTest(text=text[-20:]), self.assertRaises(ValueError):
                parse_stress_witness(text)


if __name__ == "__main__":
    unittest.main()
