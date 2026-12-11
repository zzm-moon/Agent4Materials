import copy
import unittest

from run_bounded import build_command, validate_request


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.request = {
            "cpus": 8, "memory_gib": 64, "slurm_walltime_seconds": 1800, "automatic_retries": 0,
            "tasks": [{"name": "Ag_host_near", "timeout_seconds": 1700, "atoms": 107, "dry_run": False, "method": "pbe_d3zero_2body"}],
        }

    def test_valid_pilot(self):
        validate_request(self.request)

    def test_invalid_cpu_budgets(self):
        for value in (0, 17, True, 8.0, "8"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_request(dict(self.request, cpus=value))

    def test_invalid_memory_budgets(self):
        for value in (0, 65, True, "64", 64.0):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_request(dict(self.request, memory_gib=value))

    def test_invalid_walltime(self):
        for value in (119, 1801, 150, 1800.0, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_request(dict(self.request, slurm_walltime_seconds=value))

    def test_no_automatic_retries(self):
        with self.assertRaises(ValueError):
            validate_request(dict(self.request, automatic_retries=1))

    def test_empty_tasks(self):
        with self.assertRaises(ValueError):
            validate_request(dict(self.request, tasks=[]))

    def test_duplicate_tasks(self):
        with self.assertRaises(ValueError):
            validate_request(dict(self.request, tasks=self.request["tasks"] * 2))

    def test_path_and_command_injection(self):
        for name in ("../Ag", "/Ag", "Ag;env", "Ag Au", "Ag\\Au", "银"):
            request = copy.deepcopy(self.request)
            request["tasks"][0]["name"] = name
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_request(request)

    def test_invalid_task_timeout(self):
        for value in (0, 1741, True, "10", 100.0):
            request = copy.deepcopy(self.request)
            request["tasks"][0]["timeout_seconds"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_request(request)

    def test_aggregate_timeout_budget(self):
        request = copy.deepcopy(self.request)
        request["tasks"].append(dict(request["tasks"][0], name="far", timeout_seconds=100))
        with self.assertRaises(ValueError):
            validate_request(request)

    def test_too_many_tasks(self):
        request = copy.deepcopy(self.request)
        request["tasks"] = [dict(request["tasks"][0], name="task_" + str(index), timeout_seconds=1) for index in range(33)]
        with self.assertRaises(ValueError):
            validate_request(request)

    def test_invalid_atoms(self):
        for value in (0, True, 107.0):
            request = copy.deepcopy(self.request)
            request["tasks"][0]["atoms"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_request(request)

    def test_invalid_calculation_kind(self):
        request = copy.deepcopy(self.request)
        request["tasks"][0]["dry_run"] = "false"
        with self.assertRaises(ValueError):
            validate_request(request)

    def test_unknown_method(self):
        request = copy.deepcopy(self.request)
        request["tasks"][0]["method"] = "D3"
        with self.assertRaises(ValueError):
            validate_request(request)

    def test_missing_external_timer_does_not_block_qe(self):
        command = build_command(self.request["tasks"][0], 8, "/verified/pw.x")
        self.assertEqual(command[4:], ["mpirun", "-np", "8", "/verified/pw.x", "-in", "pw.in"])
        self.assertNotIn("/usr/bin/time", command)
        self.assertEqual(command[:4], ["timeout", "--signal=TERM", "--kill-after=10", "1700"])

    def test_available_timer_is_recorded_wrapper(self):
        command = build_command(self.request["tasks"][0], 8, "/verified/pw.x", "/usr/bin/time")
        self.assertEqual(command[4:8], ["/usr/bin/time", "-v", "-o", "resource_usage.txt"])


if __name__ == "__main__":
    unittest.main()
