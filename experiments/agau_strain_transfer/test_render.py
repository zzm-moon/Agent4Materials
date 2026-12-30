"""Check offline figures against synthetic values without claiming visual QA."""
import unittest

from pathlib import Path
from render import energy_chart, force_chart, structure_chart, read_json


class TestFigures(unittest.TestCase):
    def test_structure_uses_all_actual_atoms(self):
        frames = read_json(Path(__file__).resolve().parent / "frozen_geometries.json")
        frame = next(frame for frame in frames if frame["name"] == "Ag_far_baseline")
        figure = structure_chart(frame)
        self.assertEqual(figure.count("<circle "), 31)
        self.assertEqual(figure.count("Au #31:"), 1)

    def test_no_reference_no_chart(self):
        self.assertNotIn("<svg", energy_chart({}))
        self.assertNotIn("<svg", force_chart({}, {}))

    def test_negative_energy_has_no_negative_rectangle(self):
        row = dict(mlip_shift_meV_cell=-15., F_ev=dict(dft_shift_meV_cell=20.), internal_E_ev=dict(dft_shift_meV_cell=-5.))
        figure = energy_chart({"Ag_far_compress": row})
        self.assertEqual(figure.count("<rect "), 3)
        self.assertNotIn('width="-', figure)
        self.assertIn("-15.000", figure)

    def test_zero_forces_and_point_count(self):
        values = {"Ag_far_compress": dict(forces_ev_A=[[0., 0., 0.] for _ in range(31)])}
        figure = force_chart(values, values)
        self.assertEqual(figure.count("<circle "), 93)
        self.assertNotIn("nan", figure)
        self.assertNotIn("inf", figure)


if __name__ == "__main__":
    unittest.main()
