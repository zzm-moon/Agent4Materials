import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class NewStageEvidenceTests(unittest.TestCase):
    def test_p25_gate_is_retained_as_failure(self):
        comparison = json.loads((ROOT / "p25" / "comparison.json").read_text(encoding="utf-8"))
        self.assertFalse(comparison["energy_gate_passed"])
        self.assertTrue(all(comparison["force_gates_passed"].values()))
        self.assertAlmostEqual(comparison["delta_F_meV"], 31.58888197503984, places=9)

    def test_p24b_offline_recalculation_matches_worker(self):
        result = json.loads((ROOT / "p24b_mlip_derivative_audit" / "offline_recalculation.json").read_text(encoding="utf-8"))
        self.assertTrue(result["matches_worker"])
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual(result["evaluation_log_lines"], 18)

    def test_p26_is_cpu_compatibility_only(self):
        comparison = json.loads((ROOT / "p26_hpc6_compatibility_probe" / "comparison.json").read_text(encoding="utf-8"))
        self.assertEqual(comparison["inference_device"], "CPU")
        self.assertFalse(comparison["GPU_validation"])
        self.assertFalse(comparison["componentwise_force_comparison_available"])
