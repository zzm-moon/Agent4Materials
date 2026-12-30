"""Synthetic software fixtures, not physical reference data."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from compare import compare, hash_file, load_mlip, numerical_input, read_json, verify_archive, verify_geometry, MODEL_SHA

HERE = Path(__file__).resolve().parent


class TestComparison(unittest.TestCase):
    def setUp(self):
        self.frames = read_json(HERE / "frozen_geometries.json")
        self.predictions = {frame["name"]: dict(energy_ev=-100., forces_ev_A=[[0., 0., 0.] for _ in range(31)]) for frame in self.frames}
        self.baseline = dict(rows={kind: dict(F_ev=-5000., internal_E_ev=-4999., forces_ev_A=[[0., 0., 0.] for _ in range(31)]) for kind in ("near", "far")})
        self.labels = {"Ag_far_compress": dict(F_ev=-4999.9, internal_E_ev=-4998.8, forces_ev_A=[[0., 0., 0.] for _ in range(31)])}
        self.predictions["Ag_far_compress"]["energy_ev"] = -99.85

    def test_offsets_cancel_and_conventions_are_separate(self):
        row = compare(self.frames, self.predictions, self.baseline, self.labels)["comparisons"]["Ag_far_compress"]
        self.assertAlmostEqual(row["mlip_shift_meV_cell"], 150.)
        self.assertAlmostEqual(row["F_ev"]["dft_shift_meV_cell"], 100.)
        self.assertAlmostEqual(row["F_ev"]["mlip_minus_dft_meV_cell"], 50.)
        self.assertAlmostEqual(row["internal_E_ev"]["dft_shift_meV_cell"], 200.)
        self.assertAlmostEqual(row["internal_E_ev"]["mlip_minus_dft_meV_cell"], -50.)
        self.assertAlmostEqual(row["mlip_shift_meV_atom"], 150. / 31)

    def test_no_labels_are_not_zero_errors(self):
        result = compare(self.frames, self.predictions, self.baseline, {})
        self.assertEqual(result["comparisons"], {})
        self.assertEqual(result["new_dft_labels"], 0)
        self.assertEqual(len(result["unlabelled_candidates"]), 6)
        self.assertFalse(result["model_accuracy_certified"])

    def test_force_response_separates_constant_bias(self):
        for name in ("Ag_far_baseline", "Ag_far_compress"):
            self.predictions[name]["forces_ev_A"] = [[.1, .1, .1] for _ in range(31)]
        row = compare(self.frames, self.predictions, self.baseline, self.labels)["comparisons"]["Ag_far_compress"]
        self.assertAlmostEqual(row["force_errors"]["component_rmse_ev_A"], .1)
        self.assertEqual(row["force_change_errors"]["component_rmse_ev_A"], 0.)

    def test_partial_label_is_explicit(self):
        result = compare(self.frames, self.predictions, self.baseline, self.labels)
        self.assertEqual(result["new_dft_labels"], 1)
        self.assertEqual(len(result["unlabelled_candidates"]), 5)
        self.assertIsNone(result["accuracy_threshold"])
        self.assertFalse(result["original_training_exclusion_verified"])
        self.assertEqual(result["statistically_independent_structures_claimed"], 0)

    def test_coordinates_must_match(self):
        frame = copy.deepcopy(self.frames[0])
        frame["positions_angstrom"][0][0] += .001
        with self.assertRaisesRegex(ValueError, "coordinates"):
            verify_geometry(frame, self.frames[0])

    def test_geometry_roundoff_allowed(self):
        frame = copy.deepcopy(self.frames[0])
        frame["positions_angstrom"][0][0] += 1e-14
        verify_geometry(frame, self.frames[0])

    def test_numerical_normalization_preserves_physics(self):
        source = "max_seconds=2400 degauss=0.01\nCELL_PARAMETERS angstrom\nold\nK_POINTS automatic\n8 8 8 0 0 0"
        self.assertEqual(numerical_input(source), numerical_input(source.replace("2400", "1200").replace("old", "changed")))
        self.assertNotEqual(numerical_input(source), numerical_input(source.replace("0.01", "0.02")))
        self.assertNotEqual(numerical_input(source), numerical_input(source.replace("8 8 8", "7 7 7")))


class TestMLIPLoader(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.frames = read_json(HERE / "frozen_geometries.json")
        self.frozen = read_json(HERE / "frozen_protocol.json")
        (self.root / "geometries.json").write_bytes((HERE / "frozen_geometries.json").read_bytes())
        (self.root / "source").mkdir()
        (self.root / "source/fixture.py").write_text("SYNTHETIC TEST FIXTURE")
        (self.root / "output").mkdir()
        self.request = dict(model_sha256=MODEL_SHA, geometries_sha256=self.frozen["geometries_sha256"], max_evaluations=8,
                            source_sha256={"fixture.py": hash_file(self.root / "source/fixture.py")})
        self.result = dict(model_sha256=MODEL_SHA, geometries_sha256=self.frozen["geometries_sha256"], trained=False,
                           status="COMPLETE", evaluations=8, runtime_seconds=1., records=[])
        logs = []
        for index, frame in enumerate(self.frames, 1):
            self.result["records"].append(dict(name=frame["name"], energy_ev=-100., fmax_ev_A=0., forces_ev_A=[[0., 0., 0.] for _ in range(31)]))
            logs.append(dict(evaluation=index, label=frame["name"], atoms=31, energy_ev=-100.))
        (self.root / "output/evaluations.jsonl").write_text("\n".join(json.dumps(row) for row in logs))
        self.save()

    def save(self):
        for name, data in (("request.json", self.request), ("results.json", self.result)):
            (self.root / name).write_text(json.dumps(data))
        manifest = [dict(path=path.relative_to(self.root).as_posix(), bytes=path.stat().st_size, sha256=hash_file(path))
                    for path in self.root.rglob("*") if path.is_file() and path.name != "round_archive_manifest.json"]
        (self.root / "round_archive_manifest.json").write_text(json.dumps(manifest))

    def load(self):
        return load_mlip(self.root, self.frames, self.frozen)

    def test_complete_fixture(self):
        predictions, runtime = self.load()
        self.assertEqual(len(predictions), 8)
        self.assertEqual(runtime, 1.)

    def test_tampered_archive_rejected(self):
        (self.root / "results.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "Archive byte"):
            self.load()

    def test_wrong_model_rejected(self):
        self.result["model_sha256"] = "wrong"
        self.save()
        with self.assertRaisesRegex(ValueError, "Model identity"):
            self.load()

    def test_missing_evaluation_rejected(self):
        self.result["evaluations"] = 7
        self.save()
        with self.assertRaisesRegex(ValueError, "count"):
            self.load()

    def test_reordered_frames_rejected(self):
        self.result["records"].reverse()
        self.save()
        with self.assertRaisesRegex(ValueError, "order"):
            self.load()

    def test_nonfinite_prediction_rejected(self):
        self.result["records"][0]["forces_ev_A"][0][0] = float("nan")
        self.save()
        with self.assertRaisesRegex(ValueError, "Nonfinite"):
            self.load()

    def test_receipt_log_disagreement_rejected(self):
        self.result["records"][0]["energy_ev"] = -99.
        self.save()
        with self.assertRaisesRegex(ValueError, "log energy"):
            self.load()

    def test_failed_model_not_silently_accepted(self):
        self.result["status"] = "FAILED_NO_RETRY"
        self.save()
        with self.assertRaisesRegex(ValueError, "MLIP failed"):
            self.load()


if __name__ == "__main__":
    unittest.main()
