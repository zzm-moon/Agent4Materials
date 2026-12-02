import tempfile
import unittest
from pathlib import Path

import numpy as np

from verify_evidence import contained_path, read_poscar


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.path = self.root / 'test.vasp'
        self.text = 'test\n1.0\n4 0 0\n0 4 0\n0 0 4\nAg Au\n1 1\nCartesian\n0 0 0\n2 2 0\n'
        self.path.write_text(self.text, encoding='utf-8')

    def test_contained_path(self):
        self.assertEqual(contained_path(self.root, 'test.vasp'), self.path.resolve())

    def test_reject_path_traversal(self):
        with self.assertRaises(ValueError):
            contained_path(self.root, '../outside')

    def test_species_and_geometry(self):
        cell, positions, types = read_poscar(self.path)
        np.testing.assert_array_equal(cell, np.eye(3) * 4)
        np.testing.assert_array_equal(positions, [[0, 0, 0], [2, 2, 0]])
        np.testing.assert_array_equal(types, [0, 1])

    def test_positive_scale_applies_to_cell_and_positions(self):
        self.path.write_text(self.text.replace('1.0', '2.0'))
        cell, positions, types = read_poscar(self.path)
        self.assertEqual(cell[0, 0], 8)
        self.assertEqual(positions[1, 0], 4)

    def test_reject_wrong_atom_count(self):
        self.path.write_text(self.text.replace('1 1\n', '1 2\n'))
        with self.assertRaises(ValueError):
            read_poscar(self.path)

    def test_reject_nonfinite_coordinates(self):
        self.path.write_text(self.text.replace('2 2 0', 'nan 2 0'))
        with self.assertRaises(ValueError):
            read_poscar(self.path)

    def test_reject_unknown_species(self):
        self.path.write_text(self.text.replace('Ag Au', 'Ag Cu'))
        with self.assertRaises(ValueError):
            read_poscar(self.path)

    def test_reject_unsupported_coordinate_convention(self):
        self.path.write_text(self.text.replace('Cartesian', 'Direct'))
        with self.assertRaises(ValueError):
            read_poscar(self.path)


if __name__ == '__main__':
    unittest.main()
