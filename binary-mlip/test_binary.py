import unittest

import numpy as np

from binary_core import binding_energy, distances, fcc, solute_sites, validate_structure


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.positions, self.cell = fcc(4.1, 3)
        self.types = np.arange(len(self.positions)) % 2

    def test_fcc_atom_count(self):
        self.assertEqual(len(self.positions), 108)

    def test_valid_structure(self):
        validate_structure(self.positions, self.cell, self.types)

    def test_first_shell(self):
        radii = distances(self.positions, self.positions[0], self.cell)
        self.assertEqual(np.sum(np.isclose(radii, 4.1 / np.sqrt(2))), 12)

    def test_second_shell(self):
        radii = distances(self.positions, self.positions[0], self.cell)
        self.assertEqual(np.sum(np.isclose(radii, 4.1)), 6)

    def test_periodic_distance(self):
        first = distances(self.positions, self.positions[0], self.cell)
        second = distances(self.positions + self.cell[0], self.positions[0], self.cell)
        np.testing.assert_allclose(first, second, atol=1e-12)

    def test_reject_unknown_type(self):
        self.types[0] = 2
        with self.assertRaises(ValueError):
            validate_structure(self.positions, self.cell, self.types)

    def test_reject_float_type(self):
        with self.assertRaises(ValueError):
            validate_structure(self.positions, self.cell, self.types.astype(float))

    def test_reject_missing_type(self):
        with self.assertRaises(ValueError):
            validate_structure(self.positions, self.cell, self.types[:-1])

    def test_reject_invalid_cell(self):
        with self.assertRaises(ValueError):
            validate_structure(self.positions, -self.cell, self.types)

    def test_reject_nonfinite(self):
        self.positions[0, 0] = np.nan
        with self.assertRaises(ValueError):
            validate_structure(self.positions, self.cell, self.types)

    def test_reject_over_budget(self):
        with self.assertRaises(ValueError):
            validate_structure(np.zeros((501, 3)), self.cell, np.zeros(501, dtype=int))

    def test_reject_nonorthogonal_distance_helper(self):
        self.cell[0, 1] = .1
        with self.assertRaises(ValueError):
            distances(self.positions, self.positions[0], self.cell)

    def test_shell_selection(self):
        sites = solute_sites(self.positions, self.cell)
        self.assertEqual([site['label'] for site in sites], ['shell_1', 'shell_2', 'shell_3', 'far'])
        self.assertEqual(len(set(site['site_index'] for site in sites)), 4)
        self.assertGreater(sites[-1]['distance_angstrom'], sites[2]['distance_angstrom'])

    def test_binding_sign(self):
        self.assertAlmostEqual(binding_energy(-400, -399, -395, -394.2), .2)

    def test_small_periodic_probe_has_distinct_near_far(self):
        positions, cell = fcc(4.1, 2)
        sites = solute_sites(positions, cell)
        self.assertEqual(len(positions), 32)
        self.assertEqual(len(positions[1:]), 31)
        self.assertNotEqual(sites[0]['site_index'], sites[-1]['site_index'])
        self.assertAlmostEqual(sites[0]['distance_angstrom'], 4.1 / np.sqrt(2), places=7)
        self.assertGreater(sites[-1]['distance_angstrom'], sites[0]['distance_angstrom'])

    def test_small_pair_composition_matches(self):
        positions, cell = fcc(4.1, 2)
        sites = solute_sites(positions, cell)
        for host_index in (0, 1):
            compositions = []
            for site in (sites[0], sites[-1]):
                types = np.full(len(positions), host_index, dtype=int)
                types[site['site_index']] = 1 - host_index
                validate_structure(positions[1:], cell, types[1:])
                compositions.append(np.bincount(types[1:], minlength=2))
            np.testing.assert_array_equal(compositions[0], compositions[1])
            self.assertEqual(compositions[0][host_index], 30)
            self.assertEqual(compositions[0][1 - host_index], 1)

    def test_binding_elemental_reference_cancels(self):
        host_offset, solute_offset, atoms = -6.3, 2.7, 108
        original = binding_energy(-400, -399, -395, -394.2)
        shifted = binding_energy(-400 + atoms * host_offset,
            -399 + (atoms - 1) * host_offset + solute_offset,
            -395 + (atoms - 1) * host_offset,
            -394.2 + (atoms - 2) * host_offset + solute_offset)
        self.assertAlmostEqual(original, shifted, places=10)


if __name__ == '__main__':
    unittest.main()
