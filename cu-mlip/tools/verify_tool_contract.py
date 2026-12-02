"""Offline fault injection and analytic fixtures; never evidence of Cu accuracy."""

import argparse
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from agent4materials.cu_contract import (
    MODEL_SHA256, PROTOCOL, REFERENCE, UNITS, digest, elastic_from_samples,
    file_digest, make_request, read_json, resolve_model_identity, review_result, save_json, validate_request, validate_task,
)
from agent4materials.workflow import execute_command, run_simulation


class HookeFixture:
    def __init__(self, cell):
        self.cell = cell
        self.count = 0
        self.tensor = np.zeros((6, 6))
        self.tensor[:3, :3] = 120.0
        np.fill_diagonal(self.tensor[:3, :3], 170.0)
        self.tensor[3:, 3:] = np.eye(3) * 80.0

    def evaluate(self, positions, cell, label):
        self.count += 1
        deformation = (np.linalg.inv(self.cell) @ cell).T
        strain = (deformation + deformation.T) / 2 - np.eye(3)
        voigt = np.array([strain[0, 0], strain[1, 1], strain[2, 2], 2 * strain[1, 2], 2 * strain[0, 2], 2 * strain[0, 1]])
        stress = self.tensor @ voigt
        matrix = np.array([[stress[0], stress[5], stress[4]], [stress[5], stress[1], stress[3]], [stress[4], stress[3], stress[2]]])
        energy = float(voigt @ self.tensor @ voigt / 2 * np.linalg.det(self.cell) / 160.2176634)
        return {"energy_ev": energy, "virial": -matrix * np.linalg.det(cell) / 160.2176634,
                "pressure_gpa": float(-np.trace(matrix) / 3), "fmax": 0.0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    checks = []

    def check(name, passed):
        checks.append({"name": name, "pass": bool(passed)})

    task = read_json(ROOT / "examples/cu_static_elastic.json")
    request = make_request(task, ROOT)
    save_json(output / "request.json", request)
    validate_request(request, ROOT)
    spec = importlib.util.spec_from_file_location("cu_worker_fixture", ROOT / "cu-mlip/tools/cu_worker.py")
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    class MetadataFixture:
        def __init__(self, ntypes, type_map):
            self.ntypes, self.type_map = ntypes, type_map

        def get_ntypes(self):
            return self.ntypes

        def get_type_map(self):
            return self.type_map

    observed = read_json(ROOT / "cu-mlip/data/20261201_C01_box_compat/output/result.json")["model"]
    legacy_identity = worker.read_model_identity(MetadataFixture(observed["ntypes"], observed["type_map"]), MODEL_SHA256)
    check("archived_legacy_metadata_regression", legacy_identity["model_ntypes"] == 1
          and legacy_identity["model_type_map_raw"] == [] and legacy_identity["model_type_map"] == ["Cu"])
    explicit_identity = worker.read_model_identity(MetadataFixture(1, ["Cu"]), MODEL_SHA256)
    check("explicit_Cu_map_accepted", explicit_identity["model_type_map_raw"] == ["Cu"])
    check("raw_vs_explicit_basis_distinguished", legacy_identity["type_assignment_basis"] != explicit_identity["type_assignment_basis"])
    check("numpy_ntypes_serializable", worker.read_model_identity(MetadataFixture(np.int32(1), []), MODEL_SHA256) == legacy_identity)
    for name, ntypes, type_map, sha in (
        ("unknown_hash_empty_map_rejected", 1, [], "0" * 64),
        ("unknown_hash_explicit_map_rejected", 1, ["Cu"], "0" * 64),
        ("multiple_types_empty_map_rejected", 2, [], MODEL_SHA256),
        ("multiple_types_Cu_map_rejected", 2, ["Cu"], MODEL_SHA256),
        ("boolean_ntypes_rejected", True, [], MODEL_SHA256),
        ("float_ntypes_rejected", 1.0, [], MODEL_SHA256),
        ("zero_ntypes_rejected", 0, [], MODEL_SHA256),
        ("wrong_element_raw_map_rejected", 1, ["Ni"], MODEL_SHA256),
        ("binary_raw_map_rejected", 1, ["Cu", "Al"], MODEL_SHA256),
        ("missing_raw_map_rejected", 1, None, MODEL_SHA256),
        ("string_raw_map_rejected", 1, "Cu", MODEL_SHA256),
    ):
        try:
            worker.read_model_identity(MetadataFixture(ntypes, type_map), sha)
            rejected = False
        except (TypeError, ValueError):
            rejected = True
        check(name, rejected)
    side = PROTOCOL["lattice_angstrom"] * PROTOCOL["repeats"]
    cell = np.eye(3) * side
    calculator = HookeFixture(cell)
    samples = worker.measure_elastic(calculator, np.zeros((32, 3)), cell)
    elastic = elastic_from_samples(samples)
    check("actual_strain_driver_37_evaluations", calculator.count == 37)
    check("analytic_6x6_hooke_tensor", all(np.max(np.abs(np.asarray(item["tensor_gpa"]) - calculator.tensor)) < 1e-8 for item in elastic["steps"]))
    check("analytic_energy_curvature", all(np.max(np.abs(np.asarray(item["energy_diagonal_gpa"]) - np.diag(calculator.tensor))) < 1e-8 for item in elastic["steps"]))
    fixture = output / "synthetic_fixture_NOT_CU_RESULTS"
    fixture.mkdir()
    save_json(fixture / "elastic_samples.json", samples)
    (fixture / "evaluation_log.jsonl").write_text('{"synthetic_fixture":true}\n', encoding="utf-8")
    result = {"status": "completed", "request_sha256": digest(request), "model_sha256": MODEL_SHA256,
              "model_type_map": ["Cu"], "source_sha256": request["source_sha256"], "units": UNITS,
              "reference_state": REFERENCE, "evaluations": 42, "elapsed_seconds": 1.0,
              "vacancy_formation_ev": 1.0, "elastic": elastic, "fixture_only": True}
    result.update(legacy_identity)
    basis = np.array([[0, 0, 0], [0, 0.5, 0.5], [0.5, 0, 0.5], [0.5, 0.5, 0]])
    positions = np.concatenate([(basis + [axis_x, axis_y, axis_z]) * PROTOCOL["lattice_angstrom"]
                                for axis_x in range(2) for axis_y in range(2) for axis_z in range(2)])
    for label, count in (("bulk", 32), ("vacancy", 31)):
        save_json(fixture / (label + "_final.json"), {"element": "Cu", "pbc": [True] * 3,
                  "positions_angstrom": positions[:count].tolist(), "cell_angstrom": cell.tolist()})
        result[label] = {"atoms": count, "energy_ev": -128.0 if label == "bulk" else -123.0,
                         "forces_ev_per_angstrom": [[0.0, 0.0, 0.0]] * count,
                         "optimizer": {"success": True, "iterations": 4}}
    result["artifacts_sha256"] = {path.name: file_digest(path) for path in fixture.iterdir()}
    baseline = review_result(request, result, fixture)
    check("complete_synthetic_contract_accepted", baseline["status"] == "numerical_checks_pass")
    check("pass_does_not_advance_materials", baseline["advance"] == "no")
    explicit_result = copy.deepcopy(result)
    explicit_result.update(explicit_identity)
    check("explicit_map_receipt_accepted", review_result(request, explicit_result, fixture)["status"] == "numerical_checks_pass")
    for field in ("model_ntypes", "model_type_map_raw", "type_assignment_basis", "model_card"):
        missing = copy.deepcopy(result)
        del missing[field]
        check("missing_" + field + "_rejected", review_result(request, missing, fixture)["status"] == "rejected")
    mutations = [
        ("unsupported_element", "system", "Ni"), ("md_temperature", "temperature_k", 300),
        ("path_traversal", "name", "../outside"), ("retry_disallowed", "max_retries", 1),
        ("walltime_over_budget", "walltime_seconds", 601), ("boolean_cpu", "cpus", True),
        ("cpu_hours_insufficient", "max_cpu_hours", 0.01), ("nonfinite_cpu_hours", "max_cpu_hours", float("nan")),
        ("unimplemented_operation", "operation", "binary"), ("stage_escalation", "stage", 1),
    ]
    for name, key, value in mutations:
        changed = dict(task, **{key: value})
        try:
            validate_task(changed)
            rejected = False
        except (ValueError, TypeError):
            rejected = True
        check(name, rejected)
    mutations = [
        ("unfinished", ["status"], "started"), ("request_mismatch", ["request_sha256"], "0" * 64),
        ("wrong_model", ["model_sha256"], "0" * 64), ("wrong_type_map", ["model_type_map"], ["Ni"]),
        ("raw_map_disagrees_with_assignment", ["model_type_map_raw"], ["Cu"]),
        ("foreign_element_with_resolved_Cu_rejected", ["model_type_map_raw"], ["Ni"]),
        ("wrong_model_ntypes", ["model_ntypes"], 2),
        ("missing_provenance_basis", ["type_assignment_basis"], ""),
        ("wrong_model_card", ["model_card"], "https://example.invalid/Cu"),
        ("wrong_units", ["units", "energy"], "hartree"), ("wrong_reference", ["reference_state", "vacancy_cell"], "zero_pressure"),
        ("nonfinite_energy", ["bulk", "energy_ev"], float("nan")), ("too_many_evaluations", ["evaluations"], 241),
        ("elapsed_exceeds_walltime", ["elapsed_seconds"], 601), ("atom_count_mismatch", ["vacancy", "atoms"], 32),
        ("nonconverged_force", ["bulk", "forces_ev_per_angstrom", 0], [0.01, 0, 0]),
        ("optimizer_failed", ["bulk", "optimizer", "success"], False),
        ("iteration_limit", ["bulk", "optimizer", "iterations"], 200),
        ("incorrect_formation_energy", ["vacancy_formation_ev"], 2),
        ("missing_artifacts", ["artifacts_sha256"], {}), ("invalid_artifact_hash", ["artifacts_sha256", "elastic_samples.json"], "0" * 64),
        ("missing_strain_series", ["elastic", "steps"], []),
        ("tampered_tensor", ["elastic", "steps", 2, "tensor_gpa", 0, 0], 999),
    ]
    for name, path, value in mutations:
        changed = copy.deepcopy(result)
        target = changed
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        check(name, review_result(request, changed, fixture)["status"] == "rejected")
    changed_request = copy.deepcopy(request)
    changed_request["protocol"]["force_tolerance"] = 1.0
    check("relaxed_gate_rejected", review_result(changed_request, result, fixture)["status"] == "rejected")
    overlap = read_json(fixture / "bulk_final.json")
    original_structure = copy.deepcopy(overlap)
    overlap["positions_angstrom"][1] = overlap["positions_angstrom"][0]
    save_json(fixture / "bulk_final.json", overlap)
    changed = copy.deepcopy(result)
    changed["artifacts_sha256"]["bulk_final.json"] = file_digest(fixture / "bulk_final.json")
    check("overlapping_atoms_rejected_even_with_valid_hash", review_result(request, changed, fixture)["status"] == "rejected")
    save_json(fixture / "bulk_final.json", original_structure)
    changed = copy.deepcopy(result)
    changed["artifacts_sha256"]["../request.json"] = file_digest(output / "request.json")
    check("artifact_path_traversal", review_result(request, changed, fixture)["status"] == "rejected")
    for name, malformed in (("non_object_result", []), ("empty_result", {})):
        check(name, review_result(request, malformed, fixture)["status"] == "rejected")
    save_json(fixture / "result.json", result)
    bad_json = output / "bad.json"
    for name, text in (("duplicate_json_keys", '{"name":1,"name":2}'), ("json_nan", '{"value":NaN}')):
        bad_json.write_text(text, encoding="utf-8")
        try:
            read_json(bad_json)
            rejected = False
        except ValueError:
            rejected = True
        check(name, rejected)
    timeout_dir = output / "timeout_fixture"
    timeout_dir.mkdir()
    timed = execute_command([sys.executable, "-B", "-c", "import time; time.sleep(15)"], timeout_dir, 0.3, 1)
    check("real_subprocess_timeout_no_retry", timed["status"] == "timed_out" and timed["automatic_retries"] == 0)
    runtime_dir = output / "invalid_model_fixture"
    runtime_dir.mkdir()
    save_json(runtime_dir / "request.json", request)
    bad_model = runtime_dir / "invalid.pb"
    bad_model.write_bytes(b"deliberately_invalid_model_fixture")
    outcome = run_simulation(request, runtime_dir, Path(sys.executable), bad_model)
    check("real_worker_rejects_wrong_model_before_import", outcome["execution"]["returncode"] != 0 and "Model identity mismatch" in outcome["result"].get("error", ""))
    check("failed_process_never_passes", outcome["review"]["status"] == "rejected")
    report = {"scope": "Offline software/analytic verification only; zero real Cu evaluations", "checks": checks,
              "passed": sum(item["pass"] for item in checks), "total": len(checks)}
    save_json(output / "verification.json", report)
    print(json.dumps(report, indent=2))
    return 0 if all(item["pass"] for item in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
