import unittest

from band_tail import inspect_bands


SPECTRUM = """number of Kohn-Sham states= 4
number of k points= 2
          k = 0.0000 0.0000 0.0000 ( 100 PWs)   bands (ev):

 -1.0000 2.0000 3.0000 4.0000

     occupation numbers
 1.0000 0.0000 0.0000 0.0000

          k = 0.0000 0.0000 0.5000 ( 101 PWs)   bands (ev):
 -0.9000 1.9000 3.1000 4.1000
     occupation numbers
 1.0833 0.0000 0.0000 0.0000

     the Fermi energy is 1.0000 ev
"""


class BandTailTests(unittest.TestCase):
    def test_printed_empty_tail_is_not_nbnd_convergence(self):
        result = inspect_bands(SPECTRUM)
        self.assertTrue(result["all_last_three_occupations_printed_zero"])
        self.assertFalse(result["numerical_band_count_convergence_validated"])
        self.assertEqual(result["minimum_top_band_headroom_ev"], 3)
        self.assertEqual(result["irreducible_kpoints"], 2)

    def test_nonzero_tail_is_reported(self):
        result = inspect_bands(SPECTRUM.replace("1.0833 0.0000 0.0000 0.0000", "1.0833 0.0010 0.0000 0.0000"))
        self.assertFalse(result["all_last_three_occupations_printed_zero"])
        self.assertEqual(result["max_absolute_printed_last_three_occupations"], .001)

    def test_missing_k_block_rejected(self):
        with self.assertRaises(ValueError):
            inspect_bands(SPECTRUM.replace("number of k points= 2", "number of k points= 3"))

    def test_missing_occupation_value_rejected(self):
        with self.assertRaises(ValueError):
            inspect_bands(SPECTRUM.replace("1.0833 0.0000 0.0000 0.0000", "1.0833 0.0000 0.0000"))

    def test_ambiguous_fermi_level_rejected(self):
        with self.assertRaises(ValueError):
            inspect_bands(SPECTRUM + "the Fermi energy is 1.0000 ev\n")

    def test_unsorted_eigenvalues_rejected(self):
        with self.assertRaises(ValueError):
            inspect_bands(SPECTRUM.replace("-1.0000 2.0000 3.0000 4.0000", "-1.0000 3.0000 2.0000 4.0000"))


if __name__ == "__main__":
    unittest.main()
