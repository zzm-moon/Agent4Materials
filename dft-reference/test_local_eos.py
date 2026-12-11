import unittest

import numpy as np

from local_eos import EV_A3_TO_GPA, centered_stencil_diagnostics, fit_local_quadratic


class EosTests(unittest.TestCase):
    def test_known_quadratic_recovers_minimum_and_curvature(self):
        volumes = np.array([15, 15.5, 16, 16.5, 17])
        energies = -10000 + .03 * (volumes - 16.1) ** 2
        result = fit_local_quadratic(volumes, energies)
        self.assertAlmostEqual(result["equilibrium_volume_angstrom3_per_atom"], 16.1, places=8)
        self.assertAlmostEqual(result["local_bulk_modulus_gpa"], 16.1 * .06 * EV_A3_TO_GPA, places=7)

    def test_energy_offset_does_not_change_properties(self):
        volumes = np.array([15, 15.5, 16, 16.5, 17])
        energies = .03 * (volumes - 16.1) ** 2
        before, after = fit_local_quadratic(volumes, energies), fit_local_quadratic(volumes, energies + 1e5)
        self.assertAlmostEqual(before["fcc_lattice_angstrom"], after["fcc_lattice_angstrom"], places=8)

    def test_nonbracketed_minimum_rejected(self):
        with self.assertRaises(ValueError):
            fit_local_quadratic([1, 2, 3], [9, 4, 1])

    def test_concave_curve_rejected(self):
        with self.assertRaises(ValueError):
            fit_local_quadratic([1, 2, 3], [0, 1, 0])

    def test_nonfinite_rejected(self):
        with self.assertRaises(ValueError):
            fit_local_quadratic([1, 2, 3], [0, float("nan"), 0])

    def test_duplicate_volume_rejected(self):
        with self.assertRaises(ValueError):
            fit_local_quadratic([1, 1, 2], [1, 1, 0])

    def test_five_point_stencil_recovers_quartic_derivatives(self):
        volumes = np.array([15, 15.5, 16, 16.5, 17])
        displacement = volumes - 16
        energies = -10000 - .002 * displacement + .03 * displacement ** 2 + .01 * displacement ** 3 + .004 * displacement ** 4
        result = centered_stencil_diagnostics(volumes, energies)
        self.assertAlmostEqual(result["five_point_pressure_gpa"], .002 * EV_A3_TO_GPA, places=8)
        self.assertAlmostEqual(result["five_point_curvature_ev_per_angstrom6"], .06, places=8)
        self.assertGreater(abs(result["three_point_pressure_gpa"] - result["five_point_pressure_gpa"]), .1)

    def test_stencil_volume_spacing_and_finiteness_are_required(self):
        for volumes, energies in (([1, 2, 3, 4, 6], [0] * 5), ([5, 4, 3, 2, 1], [0] * 5), ([1, 2, 3, 4, 5], [0, 0, 0, float("nan"), 0])):
            with self.subTest(volumes=volumes), self.assertRaises(ValueError):
                centered_stencil_diagnostics(volumes, energies)


if __name__ == "__main__":
    unittest.main()
