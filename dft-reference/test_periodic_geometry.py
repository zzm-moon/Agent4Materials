import unittest

from periodic_geometry import audit_structure, orthogonal_lengths, vacancy_image_distances


class GeometryTests(unittest.TestCase):
    def test_corner_center_has_eight_equivalent_images(self):
        self.assertEqual(len(vacancy_image_distances([4, 4, 4], [[8, 0, 0], [0, 8, 0], [0, 0, 8]], 7)), 8)

    def test_distance_beyond_cutoff_is_absent(self):
        self.assertEqual(vacancy_image_distances([4, 4, 4], [[8, 0, 0], [0, 8, 0], [0, 0, 8]], 6), [])

    def test_periodic_wrapping(self):
        cell = [[8, 0, 0], [0, 8, 0], [0, 0, 8]]
        self.assertEqual(vacancy_image_distances([9, 1, 1], cell, 3), vacancy_image_distances([1, 1, 1], cell, 3))

    def test_skew_cell_rejected(self):
        with self.assertRaises(ValueError):
            orthogonal_lengths([[8, 1, 0], [0, 8, 0], [0, 0, 8]])

    def test_fraction_denominators_are_distinct(self):
        result = audit_structure({"cell": [[8, 0, 0], [0, 8, 0], [0, 0, 8]], "positions": [[2, 0, 0], [4, 4, 4]], "labels": ["Ag", "Au"]}, "Ag")
        self.assertAlmostEqual(result["vacancy_site_fraction"], 1 / 3)
        self.assertAlmostEqual(result["solute_occupied_atom_fraction"], 1 / 2)

    def test_multiple_solutes_rejected(self):
        with self.assertRaises(ValueError):
            audit_structure({"cell": [[8, 0, 0], [0, 8, 0], [0, 0, 8]], "positions": [[2, 0, 0], [4, 4, 4]], "labels": ["Au", "Au"]}, "Ag")


if __name__ == "__main__":
    unittest.main()
