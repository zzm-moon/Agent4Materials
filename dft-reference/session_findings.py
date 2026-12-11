import argparse
import json
import pathlib

from audit_session import audit, load_public_tasks, read_json
from qe_reference import digest, write_json


REFINEMENTS = (
    ("cutoff", "ag_pair_c80_k3.json", "ag_cutoff_sensitivity.json", "Ag_small_near_c80_k3", "Ag_small_far_c80_k3"),
    ("kmesh", "ag_pair_c60_k4.json", "ag_kmesh_sensitivity.json", "Ag_small_near_c60_k4", "Ag_small_far_c60_k4"),
    ("smearing", "ag_pair_c60_k3_sigma01.json", "ag_smearing_sensitivity.json", "Ag_small_near_c60_k3_sigma01", "Ag_small_far_c60_k3_sigma01"),
)


def build_findings(root):
    checked = audit(root)
    tasks, counts, input_count = load_public_tasks(root)
    summary = read_json(root / "completed_summary.json")
    defect_geometries = {
        json.dumps({key: entry["geometry"][key] for key in ("signature", "labels", "positions_angstrom")}, sort_keys=True)
        for entry in tasks.values() if entry["parsed"]["accepted"] and entry["parsed"]["calculation_kind"] == "scf_single_point" and entry["parsed"]["expected_atoms"] > 1
    }
    coordinate_geometries = {
        json.dumps({"cell": entry["geometry"]["signature"]["cell_angstrom"], "labels": entry["geometry"]["labels"],
                    "positions": entry["geometry"]["positions_angstrom"]}, sort_keys=True)
        for entry in tasks.values() if entry["parsed"]["accepted"] and entry["parsed"]["calculation_kind"] == "scf_single_point" and entry["parsed"]["expected_atoms"] > 1
    }
    baseline = read_json(root / "ag_pair_c60_k3.json")
    protocol = read_json(root / "protocol.json")
    records = [dict(item, run=run["run"], scheduler=run.get("scheduler_terminal"))
               for run in summary["runs"] for item in run["tasks"]]
    evidence_files = {"completed_summary.json", "protocol.json", "input_manifest.json", "source_audit.json", "ag_pair_c60_k3.json"}
    refinements = []
    for kind, pair_file, sensitivity_file, near_name, far_name in REFINEMENTS:
        pair_path = root / pair_file
        sensitivity_path = root / sensitivity_file
        member_records = {}
        for member, task_name in (("near", near_name), ("far", far_name)):
            found = [item for item in records if item["name"] == task_name]
            if len(found) != 1:
                raise ValueError("Selected refinement task identity is ambiguous")
            member_records[member] = found[0]
        accepted = all(item["current_status"] == "ACCEPTED_SCF" for item in member_records.values())
        if pair_path.exists() != sensitivity_path.exists():
            raise ValueError("Pair and sensitivity must be published together")
        if pair_path.exists() and not accepted:
            raise ValueError("An incomplete pair cannot have a reported refinement")
        sensitivity = read_json(sensitivity_path) if pair_path.exists() else None
        if sensitivity:
            evidence_files.update((pair_file, sensitivity_file))
        status = "INCOMPLETE_PAIR"
        if sensitivity:
            status = "WITHIN_LOCAL_TOLERANCE" if sensitivity["comparison_valid"] and sensitivity["within_tolerance"] else "DOES_NOT_PASS_LOCAL_TOLERANCE"
        near_task = tasks.get((member_records["near"]["run"], near_name))
        near_change = None
        if near_task and near_task["parsed"]["accepted"]:
            near_change = (near_task["parsed"]["energy_ev"] - baseline["near"]["parsed"]["energy_ev"]) * 1000
        refinements.append({
            "kind": kind, "status": status,
            "near_task": near_name, "far_task": far_name,
            "near_status": member_records["near"]["current_status"], "far_status": member_records["far"]["current_status"],
            "far_scheduler_state": (member_records["far"]["scheduler"] or {}).get("state"),
            "paired_change_mev": None if sensitivity is None else sensitivity["observed_change_mev"],
            "near_only_total_energy_change_mev": near_change,
            "near_only_change_is_pair_error_bound": False,
            "tolerance_mev": protocol["acceptance"]["numerical_property_target_mev"],
        })
    primary = baseline["comparison"]
    budget = protocol["budgets"]
    resource = {
        "submissions": summary["submission_count"], "submission_limit": budget["max_submissions"],
        "reserved_logical_cpu_hours": summary["reserved_core_hours"], "reservation_limit_cpu_hours": budget["max_requested_core_hours"],
        "allocated_elapsed_logical_cpu_hours": summary["allocated_elapsed_core_hours"],
        "all_jobs_terminal": all(item["scheduler"] and item["scheduler"]["state"] in ("COMPLETED", "FAILED", "DEADLINE", "TIMEOUT", "CANCELLED", "OUT_OF_MEMORY") for item in summary["resource_accounting"]),
        "automatic_retries": 0,
        "scope": "Allocated logical CPUs times scheduler elapsed, not effective CPU utilization; queued-only jobs can have zero allocated runtime",
    }
    if resource["submissions"] > resource["submission_limit"] or resource["reserved_logical_cpu_hours"] > resource["reservation_limit_cpu_hours"]:
        raise ValueError("Frozen resource budget exceeded")
    return {
        "study": "20261204_dft_sop", "counts": counts, "inputs": input_count,
        "distinct_accepted_defect_geometries": len(coordinate_geometries),
        "distinct_defect_geometry_method_combinations": len(defect_geometries),
        "offline_consistency_passed": checked["audit_passed"],
        "primary_result": {"atoms": 31, "host": "Ag", "solute": "Au", "definition": "Delta = far minus near",
                           "mlip_delta_mev": primary["mlip_delta_ev"] * 1000,
                           "reference_delta_mev": primary["reference_delta_ev"] * 1000,
                           "reference_minus_mlip_mev": primary["reference_minus_mlip_delta_ev"] * 1000,
                           "same_order": primary["same_order_as_mlip"],
                           "maximum_reference_force_ev_per_angstrom": primary["max_force_ev_per_angstrom"]},
        "refinements": refinements, "resources": resource,
        "scientific_status": "Independent fixed-geometry paired reference obtained; full numerical and physical validation remain open",
        "fully_converged_reference": False, "dft_relaxed_binding_energy": False,
        "original_107_atom_target_validated": False, "checkpoint_method_matched": False,
        "new_material_or_dynamics_automatically_authorized": False,
        "evidence_sha256": {name: digest(root / name) for name in sorted(evidence_files)},
        "next_minimal_work": [
            {"priority": 1, "action": "Obtain the two missing far-side single points from the unchanged frozen D13 inputs",
             "max_submissions": 1, "mpi_ranks": 8, "conservative_logical_cpus": 16, "memory_gib": 64,
             "walltime_seconds": 1680, "per_call_outer_seconds": [900, 700], "automatic_retries": 0,
             "reserved_core_hours": 16 * 1680 / 3600, "status": "PROPOSED_NOT_SUBMITTED",
             "prerequisite": "A new explicit resource budget and a freshly checked queue/time window; verify input hashes before reuse",
             "stop_rule": "No result or failed threshold remains a failure; do not extend this budget or relax thresholds automatically"},
            {"priority": 2, "action": "Recompute paired k-mesh and smearing sensitivity offline; do not substitute one-sided absolute energy shifts",
             "new_dft_calls": 0, "condition": "Both matching far-side outputs pass the strict parser and identity checks"},
            {"priority": 3, "action": "Only after reference-method and numerical review, design bounded DFT geometry relaxation or another numerical refinement",
             "status": "NOT_BUDGETED_NOT_AUTHORIZED", "condition": "Choose based on actual paired results and residual forces, not desired sign"},
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    result = build_findings(arguments.experiment)
    result["script_sha256"] = digest(__file__)
    write_json(arguments.output, result)
    print(json.dumps({"counts": result["counts"], "resources": result["resources"]}, indent=2))


if __name__ == "__main__":
    main()
