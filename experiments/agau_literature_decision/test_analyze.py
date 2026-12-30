import json
from pathlib import Path
import tempfile
import unittest

from analyze import INPUTS, ROOT, analyse, decompose


class AnalysisTests(unittest.TestCase):
    def test_archived_analysis_matches_recomputed_receipts(self):
        saved = json.loads((ROOT / "experiments/agau_literature_decision/analysis.json").read_text(encoding="utf-8"))
        self.assertEqual(analyse(), saved)

    def test_roundtrip(self):
        for minus, plus in ((44.3, 240.3), (-2, 2), (3, 3)):
            result = decompose(minus, plus)
            self.assertAlmostEqual(result["even"] - result["odd"], minus)
            self.assertAlmostEqual(result["even"] + result["odd"], plus)

    def test_parity(self):
        self.assertEqual(decompose(3, 3)["odd"], 0)
        self.assertEqual(decompose(-3, 3)["even"], 0)

    def test_nonfinite_rejected(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            with self.assertRaises(ValueError):
                decompose(value, 1)

    def test_archived_results(self):
        result = analyse()
        self.assertAlmostEqual(result["MLIP_minus_QE_F"]["odd"], 43.53997552532718)
        self.assertAlmostEqual(result["MLIP_minus_QE_F"]["even"], -10.740195283851516)
        self.assertEqual(result["new_simulations"], 0)
        self.assertFalse(result["model_identity_proven"])
        self.assertFalse(result["local_pilot"]["dft_label_present_in_archived_round"])
        self.assertAlmostEqual(result["local_pilot"]["energy_change_meV_cell"], 2.4613007239793205)
        self.assertEqual(len(result["input_receipts"]), 6)

    def test_digest_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            for relative in INPUTS.values():
                target = temporary / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / relative).read_bytes())
            target = temporary / INPUTS["protocol"]
            protocol = json.loads(target.read_text(encoding="utf-8"))
            protocol["geometries_sha256"] = "invalid"
            target.write_text(json.dumps(protocol), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "geometry digest"):
                analyse(temporary)


if __name__ == "__main__":
    unittest.main()
