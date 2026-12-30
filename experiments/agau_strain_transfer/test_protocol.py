"""Software tests, not additional DFT calculations."""
import copy
import json
from pathlib import Path
import unittest
from protocol import deform, read_structure, render_input, validate_structure, force_metrics, digest_bytes

HERE = Path(__file__).resolve().parent


class TestProtocol(unittest.TestCase):
    def setUp(self):
        self.frames = json.loads((HERE / "frozen_geometries.json").read_text())
        self.parent = self.frames[1]

    def test_frozen_identity_and_selection(self):
        protocol = json.loads((HERE / "frozen_protocol.json").read_text())
        self.assertEqual(digest_bytes((HERE / "frozen_geometries.json").read_bytes()), protocol["geometries_sha256"])
        self.assertEqual(protocol["selected_dft"], ["Ag_far_compress", "Ag_far_expand"])
        self.assertEqual(sum(frame["candidate"] for frame in self.frames), 6)
        self.assertEqual(len({frame["name"] for frame in self.frames}), 8)

    def test_all_frames_valid(self):
        for frame in self.frames:
            self.assertGreater(validate_structure(frame), 2)

    def test_scale_preserves_fractional_coordinates_and_parent(self):
        before = copy.deepcopy(self.parent)
        frame = deform(self.parent, "test", scale=.99)
        self.assertEqual(before, self.parent)
        for atom in range(31):
            for axis in range(3):
                self.assertAlmostEqual(frame["positions_angstrom"][atom][axis]/frame["cell_angstrom"][axis][axis],
                                       self.parent["positions_angstrom"][atom][axis]/self.parent["cell_angstrom"][axis][axis])
        self.assertAlmostEqual(frame["volume_ratio"], .970299)

    def test_au_shift_only(self):
        frame = deform(self.parent, "shift", au_shift=.03)
        self.assertEqual(frame["positions_angstrom"][:-1], self.parent["positions_angstrom"][:-1])
        self.assertAlmostEqual(frame["positions_angstrom"][-1][0]-self.parent["positions_angstrom"][-1][0], .03)

    def test_invalid_deformation_rejected(self):
        with self.assertRaises(ValueError):
            deform(self.parent, "bad", scale=.5)

    def test_close_contact_rejected(self):
        self.parent["positions_angstrom"][1] = self.parent["positions_angstrom"][0][:]
        with self.assertRaisesRegex(ValueError, "close contact"):
            validate_structure(self.parent)

    def test_species_order_rejected(self):
        self.parent["labels"][0] = "Au"
        with self.assertRaises(ValueError):
            validate_structure(self.parent)

    def test_nonfinite_rejected(self):
        self.parent["positions_angstrom"][0][0] = float("nan")
        with self.assertRaises(ValueError):
            validate_structure(self.parent)

    def test_input_roundtrip(self):
        template = "&CONTROL max_seconds=123, /\nCELL_PARAMETERS angstrom\nold\nATOMIC_POSITIONS angstrom\nold\nK_POINTS automatic\n8 8 8 0 0 0\n"
        rendered = render_input(template, self.parent)
        restored = read_structure(rendered)
        self.assertEqual(restored["labels"], self.parent["labels"])
        self.assertIn("max_seconds=2400", rendered)
        for actual, expected in zip(restored["positions_angstrom"], self.parent["positions_angstrom"]):
            for value, target in zip(actual, expected):
                self.assertAlmostEqual(value, target, places=12)

    def test_force_component_convention(self):
        reference = [[0., 0., 0.] for _ in range(31)]
        prediction = [[1., 1., 1.] for _ in range(31)]
        result = force_metrics(prediction, reference)
        self.assertEqual(result["component_rmse_ev_A"], 1.)
        self.assertAlmostEqual(result["max_vector_error_ev_A"], 3**.5)

    def test_force_shape_rejected(self):
        with self.assertRaises(ValueError):
            force_metrics([], [])


if __name__ == "__main__":
    unittest.main()
