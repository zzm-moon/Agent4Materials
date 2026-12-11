import pathlib
import tempfile
import unittest

from qe_reference import RY_TO_EV, make_input, parse_output, read_poscar


VALID = """Program PWSCF v.7.3.1 starts
number of atoms/cell = 1
! total energy = -20.00000000 Ry
estimated scf accuracy < 2.0E-10 Ry
convergence has been achieved in 12 iterations
Forces acting on atoms (cartesian axes, Ry/au):

atom 1 type 1 force = 0.00000000 0.00000000 0.00000000
JOB DONE.
"""


class ParserTests(unittest.TestCase):
    def test_complete_scf(self):
        result = parse_output(VALID, 0, 1)
        self.assertTrue(result["accepted"])
        self.assertAlmostEqual(result["energy_ev"], -20 * RY_TO_EV)
        self.assertFalse(result["independent_defect_validation"])
        self.assertFalse(result["numerically_converged_reference"])

    def test_no_exit_code_substitute(self):
        self.assertFalse(parse_output(VALID, 124, 1)["accepted"])

    def test_no_job_done_substitute(self):
        self.assertFalse(parse_output(VALID.replace("convergence has been achieved", "absent"), 0, 1)["accepted"])

    def test_reject_no_completion(self):
        self.assertFalse(parse_output(VALID.replace("JOB DONE.", ""), 0, 1)["accepted"])

    def test_reject_failed_scf(self):
        result = parse_output(VALID + "convergence NOT achieved", 0, 1)
        self.assertFalse(result["accepted"])
        self.assertIsNone(result["energy_ev"])

    def test_reject_wrong_atoms(self):
        self.assertFalse(parse_output(VALID, 0, 107)["accepted"])

    def test_reject_bad_accuracy(self):
        self.assertFalse(parse_output(VALID.replace("2.0E-10", "2.0E-5"), 0, 1)["accepted"])

    def test_reject_missing_forces(self):
        self.assertFalse(parse_output(VALID.replace("force =", "missing ="), 0, 1)["accepted"])

    def test_reject_duplicate_run(self):
        self.assertFalse(parse_output(VALID + VALID, 0, 1)["accepted"])

    def test_verbose_contributions_are_not_total_forces(self):
        text = VALID.replace("JOB DONE.", "The ionic contribution to forces\natom 1 type 1 force = 99.0 22.0 11.0\nJOB DONE.")
        result = parse_output(text, 0, 1)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["forces_ev_per_angstrom"], [[0.0, 0.0, 0.0]])

    def test_reject_force_without_total_section(self):
        text = VALID.replace("Forces acting on atoms (cartesian axes, Ry/au):", "The ionic contribution to forces")
        self.assertFalse(parse_output(text, 0, 1)["accepted"])

    def test_reject_duplicate_total_force_sections(self):
        section = "Forces acting on atoms (cartesian axes, Ry/au):\n\natom 1 type 1 force = 0.0 0.0 0.0\n"
        self.assertFalse(parse_output(VALID + section, 0, 1)["accepted"])

    def test_reject_missing_total_force_with_contribution_available(self):
        text = VALID.replace("atom 1 type 1 force", "The ionic contribution to forces\natom 1 type 1 force")
        self.assertFalse(parse_output(text, 0, 1)["accepted"])

    def test_dryrun_no_energy(self):
        result = parse_output("Program PWSCF v.7.3.1 starts\nnumber of atoms/cell = 107\nEstimated max dynamical RAM per process > 1.50 GB\nJOB DONE.", 0, 107, True)
        self.assertTrue(result["accepted"])
        self.assertIsNone(result["energy_ev"])

    def test_dryrun_not_scf(self):
        self.assertFalse(parse_output(VALID, 0, 1, True)["accepted"])

    def test_program_banner_required(self):
        self.assertFalse(parse_output(VALID.replace("Program PWSCF", "Program OTHER"), 0, 1)["accepted"])

    def test_second_incomplete_force_block_rejected(self):
        text = VALID + "\nForces acting on atoms (cartesian axes, Ry/au):\n\n"
        self.assertFalse(parse_output(text, 0, 1)["accepted"])

    def test_force_diagnostics(self):
        result = parse_output(VALID, 0, 1)
        self.assertEqual(result["max_force_ev_per_angstrom"], 0.0)
        self.assertEqual(result["net_force_ev_per_angstrom"], [0.0, 0.0, 0.0])

    def test_energy_conventions_remain_separate(self):
        text = VALID + "\nsmearing contrib. (-TS) = 0.1 Ry\ninternal energy E=F+TS = -10.1 Ry\nDFT-D3 Dispersion = -0.2 Ry\n"
        result = parse_output(text, 0, 1)
        self.assertAlmostEqual(result["diagnostics"]["smearing_correction_ev"], 0.1 * RY_TO_EV)
        self.assertAlmostEqual(result["diagnostics"]["d3_energy_ev"], -0.2 * RY_TO_EV)

    def test_real_qe_verbose_excerpt(self):
        path = pathlib.Path(__file__).with_name("fixtures") / "qe731_ag_pbe_d3_excerpt.out"
        result = parse_output(path.read_text(encoding="utf-8"), 0, 1)
        self.assertTrue(result["accepted"], result["rejection_reasons"])
        self.assertAlmostEqual(result["energy_ev"], -355.33990162 * RY_TO_EV)
        self.assertEqual(result["diagnostics"]["pressure_kbar"], -0.4)
        self.assertEqual(result["max_force_ev_per_angstrom"], 0.0)


class InputTests(unittest.TestCase):
    def setUp(self):
        self.structure = {"cell": [[4, 0, 0], [0, 4, 0], [0, 0, 4]], "positions": [[0, 0, 0]], "labels": ["Ag"]}

    def test_explicit_d3(self):
        text = make_input(self.structure, "test", "pbe_d3zero_2body", 8)
        self.assertIn("dftd3_version=3, dftd3_threebody=.false.", text)
        self.assertIn("ecutrho=480", text)

    def test_pbe_no_silent_d3(self):
        self.assertIn("vdw_corr='none'", make_input(self.structure, "test", "pbe", 8))

    def test_bounded_initialization(self):
        self.assertIn("nstep=0", make_input(self.structure, "test", "pbe", 2, True))

    def test_unknown_method(self):
        with self.assertRaises(ValueError):
            make_input(self.structure, "test", "unknown", 2)

    def test_reject_injected_name(self):
        with self.assertRaises(ValueError):
            make_input(self.structure, "../bad'", "pbe", 2)

    def test_source_candidates(self):
        root = pathlib.Path(__file__).resolve().parents[1] / "experiments/20261203/reference_candidates"
        for name in ("Ag_host_shell_1", "Ag_host_far", "Au_host_shell_1", "Au_host_far"):
            structure = read_poscar(root / (name + ".vasp"))
            self.assertEqual(len(structure["labels"]), 107)
            self.assertEqual(set(structure["labels"]), {"Ag", "Au"})

    def test_reject_other_coordinate_convention(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "POSCAR"
            path.write_text("test\n1\n4 0 0\n0 4 0\n0 0 4\nAg\n1\nDirect\n0 0 0\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_poscar(path)


if __name__ == "__main__":
    unittest.main()
