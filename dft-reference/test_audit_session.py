import copy
import pathlib
import unittest
from unittest import mock

import audit_session


ROOT = pathlib.Path(__file__).resolve().parents[1] / "experiments/20261204_dft_sop"


class EvidenceAuditTests(unittest.TestCase):
    def test_current_public_evidence_is_consistent(self):
        result = audit_session.audit(ROOT)
        self.assertTrue(result["audit_passed"])
        self.assertGreaterEqual(result["pairs_checked"], 2)
        self.assertFalse(result["scientific_accuracy_accepted"])
        self.assertFalse(result["fully_converged_reference"])

    def test_paths_cannot_escape(self):
        for path in ("../outside.json", "C:/outside.json", "/outside.json", "folder\\outside.json"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                audit_session.contained_file(ROOT, path)

    def test_nonfinite_values_are_not_equal_evidence(self):
        self.assertFalse(audit_session.equal_value(float("nan"), float("nan")))
        self.assertFalse(audit_session.equal_value(float("inf"), float("inf")))
        self.assertFalse(audit_session.equal_value(True, 1))

    def test_numerical_comparison_allows_only_roundoff(self):
        self.assertTrue(audit_session.equal_value(.001, .001 + 1e-13))
        self.assertFalse(audit_session.equal_value(.001, .001 + 1e-5))

    def assert_changed_document_rejected(self, filename, change):
        original_read = audit_session.read_json

        def altered_read(path):
            value = original_read(path)
            if path.name == filename:
                value = copy.deepcopy(value)
                change(value)
            return value

        with mock.patch.object(audit_session, "read_json", side_effect=altered_read):
            with self.assertRaises(ValueError):
                audit_session.audit(ROOT)

    def test_count_cannot_be_inflated(self):
        self.assert_changed_document_rejected("completed_summary.json", lambda value: value.update(accepted_scf_count=value["accepted_scf_count"] + 1))

    def test_missing_failed_task_cannot_be_silently_dropped(self):
        self.assert_changed_document_rejected("completed_summary.json", lambda value: value["runs"][-1]["tasks"].pop())

    def test_original_order_force_mapping_is_audited(self):
        self.assert_changed_document_rejected("force_transfer_near.json", lambda value: value["mlip_witness"]["positions_angstrom"][0].__setitem__(0, 123.0))

    def test_component_decomposition_cannot_be_changed(self):
        self.assert_changed_document_rejected("ag_baseline_energy_components.json", lambda value: value["differences_mev"].update(d3=0))

    def test_pressure_difference_cannot_be_removed(self):
        self.assert_changed_document_rejected("ag_stress_diagnostics.json", lambda value: value["comparison"].update(total_five_point_minus_printed_gpa=0))

    def test_printed_stress_witness_is_reparsed(self):
        self.assert_changed_document_rejected("au_stress_diagnostics.json", lambda value: value["stress_witness"].update(d3_pressure_gpa=0))

    def test_resource_totals_are_recomputed(self):
        for field in ("submission_count", "reserved_core_hours", "allocated_elapsed_core_hours", "requested_core_hours"):
            with self.subTest(field=field):
                self.assert_changed_document_rejected("completed_summary.json", lambda value: value.update({field: 0}))

    def test_failed_or_queued_resource_record_cannot_be_removed(self):
        self.assert_changed_document_rejected("completed_summary.json", lambda value: value["resource_accounting"].pop())

    def test_reserved_logical_cpus_cannot_be_replaced_with_mpi_ranks(self):
        self.assert_changed_document_rejected("completed_summary.json", lambda value: value["resource_accounting"][-2].update(reserved_cpus=8))

    def test_per_record_allocated_seconds_are_recomputed(self):
        self.assert_changed_document_rejected("completed_summary.json", lambda value: value["resource_accounting"][-2]["scheduler"].update(allocated_cpu_seconds=1))

    def test_boolean_scheduler_counts_are_rejected(self):
        self.assert_changed_document_rejected("completed_summary.json", lambda value: value["resource_accounting"][-1]["scheduler"].update(elapsed_seconds=False))

    def test_nonterminal_accounting_is_not_final(self):
        self.assert_changed_document_rejected("completed_summary.json", lambda value: value["resource_accounting"][-1]["scheduler"].update(state="PENDING"))

    def test_per_run_memory_limit_is_checked(self):
        self.assert_changed_document_rejected("completed_summary.json", lambda value: value["runs"][0].update(memory_gib=128))

    def test_stress_parser_provenance_is_checked(self):
        self.assert_changed_document_rejected("ag_stress_diagnostics.json", lambda value: value.update(script_sha256="0" * 64))

    def test_frozen_input_hash_cannot_be_replaced(self):
        self.assert_changed_document_rejected("input_manifest.json", lambda value: value["entries"][0].update(sha256="0" * 64))

    def test_pair_delta_cannot_be_changed_independently(self):
        self.assert_changed_document_rejected("ag_pair_c60_k3.json", lambda value: value["comparison"].update(reference_delta_ev=.001))

    def test_tolerance_cannot_be_relaxed_in_result(self):
        self.assert_changed_document_rejected("ag_cutoff_sensitivity.json", lambda value: value.update(tolerance_mev=20))

    def test_eos_property_cannot_be_changed_independently(self):
        self.assert_changed_document_rejected("ag_local_eos.json", lambda value: value["fit_five_points"].update(local_bulk_modulus_gpa=1))

    def test_force_metric_cannot_be_changed_independently(self):
        self.assert_changed_document_rejected("force_transfer_near.json", lambda value: value.update(component_rmse_ev_per_angstrom=0))

    def test_dft_force_array_cannot_be_changed_independently(self):
        self.assert_changed_document_rejected("force_transfer_near.json", lambda value: value["dft_forces_ev_per_angstrom"][0].__setitem__(0, 100))


if __name__ == "__main__":
    unittest.main()
