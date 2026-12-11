import unittest

from scheduler_evidence import require_terminal_snapshot


class SchedulerEvidenceTests(unittest.TestCase):
    def test_deadline_without_runtime_is_not_scientific_success(self):
        result = require_terminal_snapshot("123", "456|RUNNING\n", "123|DEADLINE|1:0|0|8|\n")
        self.assertEqual(result["state"], "DEADLINE")
        self.assertEqual(result["elapsed_seconds"], 0)
        self.assertFalse(result["scientific_success"])

    def test_completed_parent_with_steps(self):
        result = require_terminal_snapshot("123", "", "123|COMPLETED|0:0|10|16|\n123.batch|COMPLETED|0:0|10|16|\n")
        self.assertEqual(result["allocated_cpus"], 16)
        self.assertFalse(result["scientific_success"])

    def test_live_queue_overrides_stale_terminal_accounting(self):
        with self.assertRaises(ValueError):
            require_terminal_snapshot("123", "123|COMPLETING\n", "123|COMPLETED|0:0|10|16|")

    def test_missing_parent_does_not_prove_completion(self):
        for text in ("", "123.batch|COMPLETED|0:0|10|16|", "456|COMPLETED|0:0|10|16|"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                require_terminal_snapshot("123", "", text)

    def test_duplicate_parent_is_rejected(self):
        with self.assertRaises(ValueError):
            require_terminal_snapshot("123", "", "123|COMPLETED|0:0|10|16|\n123|FAILED|1:0|10|16|")

    def test_running_unknown_and_truncated_states_are_rejected(self):
        for state in ("RUNNING", "PENDING", "COMPLETING", "UNKNOWN", "CANCELLED+", ""):
            with self.subTest(state=state), self.assertRaises(ValueError):
                require_terminal_snapshot("123", "", "123|" + state + "|0:0|10|16|")

    def test_cancelled_with_reason_is_terminal_not_success(self):
        result = require_terminal_snapshot("123", "", "123|CANCELLED by 999|0:15|10|16|")
        self.assertEqual(result["state"], "CANCELLED")
        self.assertFalse(result["scientific_success"])

    def test_invalid_identifiers_and_numbers_are_rejected(self):
        for identifier in ("123;echo", "123_1", 123, ""):
            with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                require_terminal_snapshot(identifier, "", "123|COMPLETED|0:0|10|16|")
        for row in ("123|COMPLETED|?|10|16|", "123|COMPLETED|0:0||16|", "123|COMPLETED|0:0|-1|16|"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                require_terminal_snapshot("123", "", row)


if __name__ == "__main__":
    unittest.main()
