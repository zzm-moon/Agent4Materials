import copy
import pathlib
import unittest
from unittest import mock

import session_findings


ROOT = pathlib.Path(__file__).resolve().parents[1] / "experiments/20261204_dft_sop"


class SessionFindingsTests(unittest.TestCase):
    def test_missing_pairs_remain_missing(self):
        result = session_findings.build_findings(ROOT)
        for item in result["refinements"]:
            if item["kind"] in ("kmesh", "smearing"):
                self.assertEqual(item["status"], "INCOMPLETE_PAIR")
                self.assertIsNone(item["paired_change_mev"])
                self.assertIsNotNone(item["near_only_total_energy_change_mev"])
                self.assertFalse(item["near_only_change_is_pair_error_bound"])
                self.assertEqual(item["far_scheduler_state"], "DEADLINE")
        self.assertFalse(result["fully_converged_reference"])
        self.assertTrue(result["resources"]["all_jobs_terminal"])

    def test_followup_is_not_submitted_or_authorized(self):
        proposal = session_findings.build_findings(ROOT)["next_minimal_work"][0]
        self.assertEqual(proposal["status"], "PROPOSED_NOT_SUBMITTED")
        self.assertEqual(proposal["automatic_retries"], 0)
        self.assertAlmostEqual(proposal["reserved_core_hours"], 7.46666666667)

    def test_budget_overrun_is_not_hidden(self):
        original_read = session_findings.read_json

        def altered_read(path):
            value = original_read(path)
            if path.name == "completed_summary.json":
                value = copy.deepcopy(value)
                value["reserved_core_hours"] = 49
            return value

        with mock.patch.object(session_findings, "read_json", side_effect=altered_read):
            with self.assertRaises(ValueError):
                session_findings.build_findings(ROOT)


if __name__ == "__main__":
    unittest.main()
