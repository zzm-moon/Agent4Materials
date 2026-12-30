"""Compare frozen local deformations; never infer unseen labels or accuracy gates."""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

from protocol import force_metrics, read_structure

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("joint_reference_loader", HERE.parent / "agau_reference_joint_grid/analyze.py")
joint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(joint)
MODEL_SHA = "fd2df743fbde3d0d9c66c88cbcb7f3fce203224650eaf38534e3f8c3cb9c63e1"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hash_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_archive(folder):
    manifest = read_json(folder / "round_archive_manifest.json")
    require(len({row["path"] for row in manifest}) == len(manifest), "Duplicate archive paths")
    for row in manifest:
        path = Path(row["path"])
        require(not path.is_absolute() and ".." not in path.parts, "Unsafe manifest path")
        data = (folder / path).read_bytes()
        require(len(data) == row["bytes"] and hashlib.sha256(data).hexdigest() == row["sha256"], "Archive byte identity mismatch")
    return {row["path"] for row in manifest}


def verify_geometry(actual, expected):
    require(actual["labels"] == expected["labels"], "Species order differs")
    for key in ("cell_angstrom", "positions_angstrom"):
        require(len(actual[key]) == len(expected[key]), "Geometry size differs")
        for row, target in zip(actual[key], expected[key]):
            require(len(row) == len(target) and all(abs(value - truth) <= 5e-13 for value, truth in zip(row, target)), "Frozen coordinates differ")


def numerical_input(text):
    prefix = text.split("CELL_PARAMETERS angstrom\n", 1)[0]
    suffix = "K_POINTS" + text.split("K_POINTS", 1)[1]
    normalized, count = re.subn(r"max_seconds=\d+", "max_seconds=TIME", prefix + suffix)
    require(count == 1, "Missing unique runtime field")
    return normalized


def load_mlip(folder, frames, frozen):
    verify_archive(folder)
    request, result = read_json(folder / "request.json"), read_json(folder / "results.json")
    require(hash_file(folder / "geometries.json") == frozen["geometries_sha256"], "MLIP input geometry hash differs")
    require(read_json(folder / "geometries.json") == frames, "MLIP geometry contents differ")
    for name, expected in request["source_sha256"].items():
        require(hash_file(folder / "source" / name) == expected, "MLIP source hash differs")
    require(request["model_sha256"] == result["model_sha256"] == MODEL_SHA, "Model identity differs")
    require(request["geometries_sha256"] == result["geometries_sha256"] == frozen["geometries_sha256"], "Receipt geometry identity differs")
    require(result.get("trained") is False and result["status"] == "COMPLETE", "MLIP failed or training state unclear")
    require(result["evaluations"] == request["max_evaluations"] == len(frames) == 8, "Evaluation count differs")
    records = result["records"]
    require([row["name"] for row in records] == [frame["name"] for frame in frames], "MLIP frame order differs")
    logs = [json.loads(line) for line in (folder / "output/evaluations.jsonl").read_text().splitlines()]
    require(len(logs) == 8, "Evaluation log count differs")
    for index, (row, log) in enumerate(zip(records, logs), 1):
        require(joint.finite(row["energy_ev"]) and joint.finite(row["fmax_ev_A"]), "Nonfinite prediction")
        force_metrics(row["forces_ev_A"], row["forces_ev_A"])
        require(log["evaluation"] == index and log["label"] == row["name"] and log["atoms"] == 31, "Evaluation log identity differs")
        require(abs(log["energy_ev"] - row["energy_ev"]) < 1e-10, "Evaluation log energy differs")
    return {row["name"]: row for row in records}, result["runtime_seconds"]


def load_dft(folder, baseline_folder, frames, frozen):
    verify_archive(folder)
    verify_archive(baseline_folder)
    baseline = joint.read_case("P29", baseline_folder, settings=(8, .01))
    baseline_request = read_json(baseline_folder / "request.json")
    parent = next(task for task in baseline_request["tasks"] if task["name"].startswith("Ag_far_"))
    parent_text = (baseline_folder / "tasks" / parent["name"] / "pw.in").read_text()
    baseline_frame = next(frame for frame in frames if frame["name"] == "Ag_far_baseline")
    verify_geometry(read_structure(parent_text), baseline_frame)
    require(parent["input_sha256"] == baseline_frame["parent_input_sha256"], "Baseline parent hash differs")
    request = read_json(folder / "request.json")
    require(request["binary_sha256"] == joint.EXPECTED_BINARY, "DFT executable differs")
    require({key: value["sha256"] for key, value in request["pseudopotentials"].items()} == joint.EXPECTED_PSEUDOS, "Pseudopotentials differ")
    require(request["cpus"] == 16 and request["kpoint_grid"] == [8, 8, 8, 0, 0, 0] and request["smearing_width_ry"] == .01, "DFT numerical settings differ")
    require([task["name"] for task in request["tasks"]] == frozen["selected_dft"], "DFT selection differs")
    for name, expected in request["source_sha256"].items():
        require(hash_file(folder / "source" / name) == expected, "DFT source hash differs")
    result_path = folder / "results.json"
    results = read_json(result_path) if result_path.exists() else {"status": "NO_WORKER_RECEIPT", "results": []}
    rows, rejected = {}, {}
    for task in request["tasks"]:
        name = task["name"]
        frame = next(frame for frame in frames if frame["name"] == name)
        require(task["parent_input_sha256"] == parent["input_sha256"], "Deformation parent differs")
        task_folder = folder / "tasks" / name
        require(hash_file(task_folder / "pw.in") == task["input_sha256"], "DFT input hash differs")
        text = (task_folder / "pw.in").read_text()
        verify_geometry(read_structure(text), frame)
        require(numerical_input(text) == numerical_input(parent_text), "Physics changed beyond frozen geometry")
        matches = [row for row in results["results"] if row["name"] == name]
        require(len(matches) <= 1, "Duplicate solver receipts")
        if not matches or not matches[0].get("accepted") or matches[0].get("process_returncode") != 0:
            rejected[name] = matches[0] if matches else {"status": "NOT_EVALUATED"}
            continue
        recorded = matches[0]
        require(hash_file(task_folder / "pw.out") == recorded["output_sha256"], "DFT output hash differs")
        output = (task_folder / "pw.out").read_text()
        require(re.findall(r"Parallel version \(MPI\), running on\s+(\d+) processors", output) == ["16"], "MPI count differs")
        parsed = joint.parse_output(output, 0, 31)
        require(parsed["accepted"] and parsed["program_versions"] == ["7.3.1"], "Independent output reparse rejected")
        accuracy = parsed["scf_accuracy_ev"] / joint.RY_TO_EV
        require(joint.finite(accuracy) and 0 <= accuracy <= 1e-10, "Strict SCF threshold not satisfied")
        require(abs(parsed["energy_ev"] - recorded["energy_ev"]) < 1e-8, "Energy receipt differs")
        diagnostics = parsed["diagnostics"]
        require(diagnostics["total_energy_convention_printed"], "Missing F convention")
        row = dict(F_ev=parsed["energy_ev"], internal_E_ev=diagnostics["internal_energy_ev"],
                   minus_TS_ev=diagnostics["smearing_correction_ev"], forces_ev_A=parsed["forces_ev_per_angstrom"],
                   strict_scf_accuracy_ry=accuracy, input_sha256=hash_file(task_folder / "pw.in"),
                   output_sha256=hash_file(task_folder / "pw.out"), pressure_kbar=diagnostics["pressure_kbar"])
        require(all(joint.finite(row[key]) for key in ("F_ev", "internal_E_ev", "minus_TS_ev")), "Missing energy diagnostic")
        require(abs(row["F_ev"] - row["internal_E_ev"] - row["minus_TS_ev"]) < 1e-6, "Energy convention mismatch")
        force_metrics(row["forces_ev_A"], row["forces_ev_A"])
        rows[name] = row
    return baseline, rows, rejected


def compare(frames, predictions, baseline, labels):
    parent_name = "Ag_far_baseline"
    reference = baseline["rows"]["far"]
    comparisons = {}
    for name, target in labels.items():
        predicted_shift = (predictions[name]["energy_ev"] - predictions[parent_name]["energy_ev"]) * 1000
        predicted_force_change = [[value - parent for value, parent in zip(vector, base)]
                                  for vector, base in zip(predictions[name]["forces_ev_A"], predictions[parent_name]["forces_ev_A"])]
        reference_force_change = [[value - parent for value, parent in zip(vector, base)]
                                  for vector, base in zip(target["forces_ev_A"], reference["forces_ev_A"])]
        row = dict(mlip_shift_meV_cell=predicted_shift, mlip_shift_meV_atom=predicted_shift / 31,
                   force_errors=force_metrics(predictions[name]["forces_ev_A"], target["forces_ev_A"]),
                   force_change_errors=force_metrics(predicted_force_change, reference_force_change))
        for energy_key in ("F_ev", "internal_E_ev"):
            shift = (target[energy_key] - reference[energy_key]) * 1000
            row[energy_key] = dict(dft_shift_meV_cell=shift, dft_shift_meV_atom=shift / 31,
                                  mlip_minus_dft_meV_cell=predicted_shift - shift,
                                  mlip_minus_dft_meV_atom=(predicted_shift - shift) / 31)
        comparisons[name] = row
    base_errors = {kind: force_metrics(predictions["Ag_" + kind + "_baseline"]["forces_ev_A"], baseline["rows"][kind]["forces_ev_A"])
                   for kind in ("near", "far")}
    response = {}
    for kind in ("far", "near"):
        base = predictions["Ag_" + kind + "_baseline"]["energy_ev"]
        response[kind] = {frame["name"]: (predictions[frame["name"]]["energy_ev"] - base) * 1000
                          for frame in frames if frame["candidate"] and frame["arrangement"] == kind}
    return dict(comparisons=comparisons, baseline_force_errors=base_errors, mlip_response_meV_cell=response,
                new_dft_labels=len(labels), candidate_geometries=6, statistically_independent_structures_claimed=0,
                original_training_exclusion_verified=False, trained=False, model_accuracy_certified=False,
                global_reference_converged=False, accuracy_threshold=None,
                unlabelled_candidates=[frame["name"] for frame in frames if frame["candidate"] and frame["name"] not in labels],
                energy_convention="Within-method differences only. F and internal E remain separate diagnostics; neither is certified as the legacy model training label.",
                test_scope="Related local perturbations of an existing 31-atom Ag30Au1 vacancy/solute cell, not an independent benchmark.")


def reference_edge(first, last):
    require((first["grid"], last["grid"]) == (7, 8), "Expected k7 to k8 edge")
    require(first["sigma_ry"] == last["sigma_ry"] == .01, "Expected fixed smearing")
    for key in ("mpi_ranks", "binary_sha256", "pseudo_sha256", "normalized_input_sha256"):
        require(first[key] == last[key], "Reference edge identity differs: " + key)
    contrasts = {stage: {key: 1000 * (case["rows"]["far"][key] - case["rows"]["near"][key])
                         for key in ("F_ev", "internal_E_ev", "minus_TS_ev")}
                 for stage, case in (("P28", first), ("P29", last))}
    changes = {key: contrasts["P29"][key] - contrasts["P28"][key] for key in contrasts["P28"]}
    forces = {kind: force_metrics(last["rows"][kind]["forces_ev_A"], first["rows"][kind]["forces_ev_A"])["max_component_error_ev_A"]
              for kind in ("near", "far")}
    return dict(pair_values_meV=contrasts, pair_changes_meV=changes, max_force_component_change_ev_A=forces,
                energy_target_meV=joint.ENERGY_TARGET_MEV, force_target_ev_A=joint.FORCE_TARGET,
                local_pass=abs(changes["F_ev"]) <= joint.ENERGY_TARGET_MEV and all(value <= joint.FORCE_TARGET for value in forces.values()),
                global_reference_converged=False, applies_to_new_strain_structures=False,
                note="Historical P29 job collected this round. Local near/far sensitivity is not a convergence bound for newly strained structures.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--qe", type=Path, required=True)
    parser.add_argument("--mlip", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    frozen, frames = read_json(HERE / "frozen_protocol.json"), read_json(HERE / "frozen_geometries.json")
    require(hash_file(HERE / "frozen_geometries.json") == frozen["geometries_sha256"], "Frozen manifest corrupted")
    predictions, runtime = load_mlip(args.mlip, frames, frozen)
    baseline, labels, rejected = load_dft(args.qe, args.baseline, frames, frozen)
    edge = reference_edge(read_json(HERE.parent / "agau_reference_joint_grid/verified_matrix.json")["P28"], baseline)
    result = compare(frames, predictions, baseline, labels)
    result.update(rejected_dft=rejected, mlip_runtime_seconds=runtime, model_sha256=MODEL_SHA,
                  status="TWO_LABEL_PILOT_COMPLETE" if len(labels) == 2 else "PARTIAL_OR_FAILED_DFT_PILOT")
    args.output.mkdir(parents=True, exist_ok=False)
    for name, data in (("comparison.json", result), ("verified_labels.json", labels), ("verified_baseline.json", baseline), ("verified_predictions.json", predictions), ("reference_k8_extension.json", edge)):
        (args.output / name).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
