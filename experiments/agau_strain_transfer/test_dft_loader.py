"""Synthetic fixtures test guards, not electronic-structure accuracy."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from compare import hash_file, joint, load_dft, read_json
from protocol import render_input

HERE = Path(__file__).resolve().parent


class TestDFTLoader(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.qe, self.baseline = self.root / "qe", self.root / "baseline"
        self.frames = read_json(HERE / "frozen_geometries.json")
        self.frozen = read_json(HERE / "frozen_protocol.json")
        self.parent = next(frame for frame in self.frames if frame["name"] == "Ag_far_baseline")
        template = "nat=31 conv_thr=1.0d-10 max_seconds=2400 degauss=0.01\nCELL_PARAMETERS angstrom\n0 0 0\nATOMIC_POSITIONS angstrom\nAg 0 0 0\nK_POINTS automatic\n8 8 8 0 0 0\n"
        self.parent_text = render_input(template, self.parent)
        parent_dir = self.baseline / "tasks/Ag_far_fixture"
        parent_dir.mkdir(parents=True)
        (parent_dir / "pw.in").write_text(self.parent_text)
        self.parent["parent_input_sha256"] = hash_file(parent_dir / "pw.in")
        (self.baseline / "request.json").write_text(json.dumps(dict(tasks=[dict(name="Ag_far_fixture", input_sha256=self.parent["parent_input_sha256"])])))
        self.request = dict(binary_sha256=joint.EXPECTED_BINARY, cpus=16, kpoint_grid=[8, 8, 8, 0, 0, 0],
                            smearing_width_ry=.01, source_sha256={}, tasks=[],
                            pseudopotentials={symbol: dict(sha256=value) for symbol, value in joint.EXPECTED_PSEUDOS.items()})
        self.results = dict(status="COMPLETE", results=[])
        for name in self.frozen["selected_dft"]:
            task_dir = self.qe / "tasks" / name
            task_dir.mkdir(parents=True)
            frame = next(frame for frame in self.frames if frame["name"] == name)
            (task_dir / "pw.in").write_text(render_input(self.parent_text, frame))
            (task_dir / "pw.out").write_text("Parallel version (MPI), running on 16 processors\nSYNTHETIC FIXTURE\n")
            self.request["tasks"].append(dict(name=name, parent_input_sha256=self.parent["parent_input_sha256"], input_sha256=hash_file(task_dir / "pw.in")))
            self.results["results"].append(dict(name=name, accepted=True, process_returncode=0, energy_ev=-100., output_sha256=hash_file(task_dir / "pw.out")))
        self.parsed = dict(accepted=True, program_versions=["7.3.1"], scf_accuracy_ev=1e-11 * joint.RY_TO_EV, energy_ev=-100.,
                           forces_ev_per_angstrom=[[0., 0., 0.] for _ in range(31)],
                           diagnostics=dict(total_energy_convention_printed=True, internal_energy_ev=-99.9,
                                            smearing_correction_ev=-.1, pressure_kbar=0.))
        self.save()

    def save(self):
        (self.qe / "request.json").write_text(json.dumps(self.request))
        (self.qe / "results.json").write_text(json.dumps(self.results))
        for folder in (self.qe, self.baseline):
            manifest = [dict(path=path.relative_to(folder).as_posix(), bytes=path.stat().st_size, sha256=hash_file(path))
                        for path in folder.rglob("*") if path.is_file() and path.name != "round_archive_manifest.json"]
            (folder / "round_archive_manifest.json").write_text(json.dumps(manifest))

    def load(self):
        with patch.object(joint, "read_case", return_value={"rows": {}}), patch.object(joint, "parse_output", return_value=self.parsed):
            return load_dft(self.qe, self.baseline, self.frames, self.frozen)

    def test_complete(self):
        _, labels, rejected = self.load()
        self.assertEqual(set(labels), set(self.frozen["selected_dft"]))
        self.assertFalse(rejected)

    def test_timeout_is_not_a_zero_error_label(self):
        self.results["results"][0].update(accepted=False, process_returncode=124)
        self.save()
        _, labels, rejected = self.load()
        self.assertEqual(len(labels), 1)
        self.assertEqual(rejected["Ag_far_compress"]["process_returncode"], 124)

    def test_missing_task_receipt_remains_unlabelled(self):
        self.results["results"].pop()
        self.save()
        _, labels, rejected = self.load()
        self.assertEqual(len(labels), 1)
        self.assertEqual(rejected["Ag_far_expand"]["status"], "NOT_EVALUATED")

    def test_wrong_scf_threshold_rejected(self):
        self.parsed["scf_accuracy_ev"] = 1e-9 * joint.RY_TO_EV
        with self.assertRaisesRegex(ValueError, "SCF threshold"):
            self.load()

    def test_force_count_rejected(self):
        self.parsed["forces_ev_per_angstrom"].pop()
        with self.assertRaisesRegex(ValueError, "31 atoms"):
            self.load()

    def test_nonfinite_force_rejected(self):
        self.parsed["forces_ev_per_angstrom"][0][0] = float("nan")
        with self.assertRaisesRegex(ValueError, "Nonfinite force"):
            self.load()

    def test_energy_identity_rejected(self):
        self.parsed["diagnostics"]["internal_energy_ev"] += 1.
        with self.assertRaisesRegex(ValueError, "convention mismatch"):
            self.load()

    def test_output_receipt_energy_rejected(self):
        self.results["results"][0]["energy_ev"] += 1.
        self.save()
        with self.assertRaisesRegex(ValueError, "Energy receipt"):
            self.load()

    def test_unfrozen_physics_rejected_even_if_rehashed(self):
        task = self.request["tasks"][0]
        path = self.qe / "tasks" / task["name"] / "pw.in"
        path.write_text(path.read_text().replace("degauss=0.01", "degauss=0.02"))
        task["input_sha256"] = hash_file(path)
        self.save()
        with self.assertRaisesRegex(ValueError, "Physics changed"):
            self.load()

    def test_wrong_geometry_rejected_even_if_rehashed(self):
        task = self.request["tasks"][0]
        path = self.qe / "tasks" / task["name"] / "pw.in"
        frame = copy.deepcopy(next(frame for frame in self.frames if frame["name"] == task["name"]))
        frame["positions_angstrom"][0][0] += .001
        path.write_text(render_input(self.parent_text, frame))
        task["input_sha256"] = hash_file(path)
        self.save()
        with self.assertRaisesRegex(ValueError, "coordinates differ"):
            self.load()

    def test_wrong_mpi_rejected_even_if_rehashed(self):
        row = self.results["results"][0]
        path = self.qe / "tasks" / row["name"] / "pw.out"
        path.write_text(path.read_text().replace("16 processors", "8 processors"))
        row["output_sha256"] = hash_file(path)
        self.save()
        with self.assertRaisesRegex(ValueError, "MPI count"):
            self.load()

    def test_unprinted_energy_convention_rejected(self):
        self.parsed["diagnostics"]["total_energy_convention_printed"] = False
        with self.assertRaisesRegex(ValueError, "Missing F convention"):
            self.load()


if __name__ == "__main__":
    unittest.main()
