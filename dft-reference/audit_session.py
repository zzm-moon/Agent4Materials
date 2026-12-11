import argparse
import json
import math
import pathlib

from force_transfer import verify_force_witness
from energy_components import decompose_pair
from local_eos import build_curve
from pair_evidence import compare_pair, input_signature
from qe_reference import digest, write_json
from refinement_evidence import compare_refinement
from scheduler_evidence import TERMINAL_STATES
from stress_diagnostics import compare_pressure_diagnostics


def contained_file(root, relative):
    relative_path = pathlib.Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts or "\\" in relative or ":" in relative:
        raise ValueError("Evidence paths must be contained relative paths")
    target = (root / relative_path).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError:
        raise ValueError("Evidence path leaves experiment directory")
    if not target.is_file():
        raise ValueError("Referenced evidence file is missing: " + relative)
    return target


def equal_value(left, right):
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if type(left) in (int, float) and type(right) in (int, float):
        return math.isfinite(left) and math.isfinite(right) and math.isclose(left, right, rel_tol=1e-11, abs_tol=1e-10)
    if isinstance(left, dict) and isinstance(right, dict):
        return set(left) == set(right) and all(equal_value(left[key], right[key]) for key in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(equal_value(before, after) for before, after in zip(left, right))
    return type(left) is type(right) and left == right


def require_equal(left, right, context):
    if not equal_value(left, right):
        raise ValueError("Inconsistent derived evidence: " + context)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_public_tasks(root):
    manifest = read_json(root / "input_manifest.json")
    summary = read_json(root / "completed_summary.json")
    inputs = {}
    for entry in manifest["entries"]:
        key = (entry["run"], entry["task"])
        if key in inputs:
            raise ValueError("Duplicate frozen input identity")
        source = contained_file(root, entry["file"])
        if digest(source) != entry["sha256"]:
            raise ValueError("Frozen input hash mismatch")
        inputs[key] = dict(entry, geometry=None if entry["dry_run"] else input_signature(source.read_text(encoding="utf-8")))
    tasks = {}
    seen_tasks = set()
    counts = {"accepted_scf": 0, "accepted_defect_scf": 0, "accepted_initialization": 0, "rejected": 0, "not_executed": 0}
    for run in summary["runs"]:
        for item in run["tasks"]:
            task_key = (run["run"], item["name"])
            if task_key not in inputs or task_key in seen_tasks:
                raise ValueError("Missing or duplicate frozen task identity")
            seen_tasks.add(task_key)
            if "label" not in item:
                if item["current_status"] != "NOT_EXECUTED":
                    raise ValueError("Missing label for an executed task")
                if run.get("scheduler_terminal"):
                    terminal = run["scheduler_terminal"]
                    if terminal["not_in_live_queue"] is not True or terminal["scientific_success"] is not False:
                        raise ValueError("Unexecuted task cannot claim scheduler scientific success")
                counts["not_executed"] += 1
                continue
            label = read_json(contained_file(root, item["label"]))
            key = (label["run"], label["task"])
            if key != (run["run"], item["name"]) or key not in inputs or key in tasks:
                raise ValueError("Label/task identity mismatch")
            entry = inputs[key]
            require_equal(label["input_sha256"], entry["sha256"], "label input")
            require_equal(label["pseudopotentials"], entry["pseudopotentials"], "pseudopotentials")
            if entry["binary_sha256"] is not None:
                require_equal(label["binary_sha256"], entry["binary_sha256"], "binary")
            parsed = label["parsed"]
            require_equal(parsed["expected_atoms"], entry["atoms"], "atom count")
            expected_kind = "initialization_only" if entry["dry_run"] else "scf_single_point"
            require_equal(parsed["calculation_kind"], expected_kind, "calculation kind")
            expected_status = "ACCEPTED_INITIALIZATION" if parsed["accepted"] and entry["dry_run"] else "ACCEPTED_SCF" if parsed["accepted"] else "REJECTED"
            require_equal(item["current_status"], expected_status, "acceptance status")
            if parsed["accepted"] and not entry["dry_run"]:
                counts["accepted_scf"] += 1
                counts["accepted_defect_scf"] += entry["atoms"] > 1
            elif parsed["accepted"]:
                counts["accepted_initialization"] += 1
            else:
                counts["rejected"] += 1
            tasks[key] = {"task": label["task"], "input_sha256": label["input_sha256"],
                          "output_sha256": label["source_output_sha256"], "binary_sha256": label["binary_sha256"],
                          "pseudopotentials": label["pseudopotentials"], "current_parser_sha256": label["parser_sha256"],
                          "runtime_original_status": label["original_status"], "elapsed_seconds": label["elapsed_seconds"],
                          "geometry": entry["geometry"], "parsed": parsed}
    require_equal(counts["accepted_scf"], summary["accepted_scf_count"], "SCF count")
    require_equal(counts["accepted_defect_scf"], summary["accepted_defect_scf_count"], "defect SCF count")
    if not inputs or not tasks:
        raise ValueError("Empty evidence does not pass an audit")
    if seen_tasks != set(inputs):
        raise ValueError("Frozen inputs and reported tasks must have identical coverage")
    return tasks, counts, len(inputs)


def locate_task(tasks, task_name, input_sha256=None):
    found = [entry for entry in tasks.values() if entry["task"] == task_name and (input_sha256 is None or entry["input_sha256"] == input_sha256)]
    if len(found) != 1:
        raise ValueError("Expected one matching public task")
    return found[0]


def audit_resources(root):
    summary = read_json(root / "completed_summary.json")
    budgets = read_json(root / "protocol.json")["budgets"]
    mlip_run = read_json(root / "small_cell_candidates/manifest.json")["run"]
    runs = {entry["run"]: entry for entry in summary["runs"]}
    if len(runs) != len(summary["runs"]) or mlip_run in runs:
        raise ValueError("Duplicate or ambiguous resource run identity")
    records = summary["resource_accounting"]
    identifiers = [entry["run"] for entry in records]
    if len(set(identifiers)) != len(records) or set(identifiers) != set(runs) | {mlip_run}:
        raise ValueError("Resource accounting must cover every DFT and MLIP submission exactly once")
    reserved_hours, requested_hours, allocated_seconds = 0.0, 0.0, 0
    for record in records:
        scheduler = record["scheduler"]
        values = [record["requested_ranks"], record["reserved_cpus"], record["walltime_seconds"],
                  scheduler["allocated_cpus"], scheduler["elapsed_seconds"], scheduler["allocated_cpu_seconds"]]
        if any(type(value) is not int or value < 0 for value in values):
            raise ValueError("Resource accounting requires nonnegative integer counts, not booleans")
        ranks, reserved, walltime, allocated, elapsed, cpu_seconds = values
        if not 0 < ranks <= reserved <= budgets["max_cpus_each"] or allocated > budgets["max_cpus_each"]:
            raise ValueError("Resource CPU reservation is outside the frozen budget")
        if not 0 < walltime <= budgets["max_walltime_seconds_each"] or (elapsed > 0 and allocated == 0):
            raise ValueError("Invalid resource time/allocation")
        if scheduler["state"] not in TERMINAL_STATES:
            raise ValueError("A final resource report requires terminal job accounting")
        require_equal(cpu_seconds, allocated * elapsed, record["run"] + ":allocated CPU-seconds")
        reserved = reserved * walltime / 3600
        require_equal(record["reserved_core_hours"], reserved, record["run"] + ":reservation")
        reserved_hours += reserved
        requested_hours += ranks * walltime / 3600
        allocated_seconds += cpu_seconds
        if record["run"] in runs:
            run = runs[record["run"]]
            require_equal(run["cpus"], ranks, record["run"] + ":requested ranks")
            require_equal(run["walltime_seconds"], walltime, record["run"] + ":walltime")
            require_equal(run["automatic_retries"], budgets["automatic_retries"], record["run"] + ":retries")
            if type(run["memory_gib"]) is not int or not 0 < run["memory_gib"] <= budgets["max_memory_gib_each"]:
                raise ValueError("DFT memory request exceeds the frozen budget")
    require_equal(summary["submission_count"], len(records), "submission accounting count")
    require_equal(summary["reserved_core_hours"], reserved_hours, "total reserved CPU-hours")
    require_equal(summary["requested_core_hours"], requested_hours, "total rank-hours")
    require_equal(summary["allocated_elapsed_core_hours"], allocated_seconds / 3600, "total allocated CPU-hours")
    if len(records) > budgets["max_submissions"] or reserved_hours > budgets["max_requested_core_hours"]:
        raise ValueError("Frozen aggregate resource budget exceeded")
    return {"submissions_checked": len(records), "reserved_logical_cpu_hours": reserved_hours,
            "allocated_elapsed_logical_cpu_hours": allocated_seconds / 3600,
            "scope": "Arithmetic and published request/accounting consistency, not live scheduler authentication or CPU utilization"}


def audit(root):
    tasks, counts, input_count = load_public_tasks(root)
    resources = audit_resources(root)
    pairs = {}
    for path in sorted(root.glob("*_pair_*.json")):
        pair = read_json(path)
        for member in ("near", "far"):
            saved = pair[member]
            current = locate_task(tasks, saved["task"], saved["input_sha256"])
            require_equal(saved, current, path.name + ":" + member)
        require_equal(pair["comparison"], compare_pair(pair["near"], pair["far"], pair["comparison"].get("mlip_delta_ev")), path.name)
        pairs[digest(path)] = pair
    refinements = []
    tolerance = read_json(root / "protocol.json")["acceptance"]["numerical_property_target_mev"]
    for path in sorted(root.glob("*_sensitivity.json")):
        saved = read_json(path)
        if "comparison_valid" not in saved:
            continue
        baseline = pairs.get(saved["baseline_sha256"])
        refined = pairs.get(saved["refined_sha256"])
        if baseline is None or refined is None:
            raise ValueError("Missing or changed pair behind refinement")
        current = compare_refinement(baseline, refined, saved["kind"], tolerance)
        current.update(baseline_sha256=saved["baseline_sha256"], refined_sha256=saved["refined_sha256"])
        require_equal(saved, current, path.name)
        refinements.append({"file": path.name, "comparison_valid": saved["comparison_valid"], "within_tolerance": saved["within_tolerance"]})
    eos_files = []
    for path in sorted(root.glob("*_local_eos.json")):
        saved = read_json(path)
        samples = [locate_task(tasks, point["task"], point["input_sha256"]) for point in saved["points"]]
        current = build_curve(samples, saved["element"])
        current["script_sha256"] = digest(pathlib.Path(__file__).with_name("local_eos.py"))
        require_equal(saved, current, path.name)
        eos_files.append(path.name)
    force_files = []
    for path in sorted(root.glob("force_transfer_*.json")):
        saved = read_json(path)
        reference = locate_task(tasks, saved["dft_task"], saved["dft_input_sha256"])
        require_equal(saved["dft_forces_ev_per_angstrom"], reference["parsed"]["forces_ev_per_angstrom"], path.name + ":forces")
        require_equal(saved["dft_output_sha256"], reference["output_sha256"], path.name + ":output")
        current = verify_force_witness(saved, reference["geometry"])
        require_equal(saved["mlip_witness"]["model_sha256"], read_json(root / "small_cell_candidates/manifest.json")["model_sha256"], path.name + ":model")
        require_equal({key: saved[key] for key in current}, current, path.name)
        force_files.append(path.name)
    component_files = []
    for path in sorted(root.glob("*_energy_components.json")):
        saved = read_json(path)
        pair = pairs.get(saved["pair_sha256"])
        if pair is None:
            raise ValueError("Missing or changed pair behind energy decomposition")
        current = decompose_pair(pair)
        current.update(pair_sha256=saved["pair_sha256"], script_sha256=digest(pathlib.Path(__file__).with_name("energy_components.py")))
        require_equal(saved, current, path.name)
        component_files.append(path.name)
    stress_files = []
    for path in sorted(root.glob("*_stress_diagnostics.json")):
        saved = read_json(path)
        require_equal(saved["script_sha256"], digest(pathlib.Path(__file__).with_name("stress_diagnostics.py")), path.name + ":script")
        eos_path = root / (saved["symbol"].lower() + "_local_eos.json")
        require_equal(saved["eos_sha256"], digest(eos_path), path.name + ":EOS")
        eos = read_json(eos_path)
        energies = [locate_task(tasks, point["task"], point["input_sha256"])["parsed"]["diagnostics"]["d3_energy_ev"] for point in eos["points"]]
        require_equal(saved["dispersion_energies_ev"], energies, path.name + ":D3 energies")
        central = locate_task(tasks, saved["central_task"])
        require_equal(saved["central_output_sha256"], central["output_sha256"], path.name + ":output")
        require_equal(saved["stress_witness"]["total_pressure_gpa"], central["parsed"]["diagnostics"]["pressure_kbar"]/10, path.name + ":pressure")
        require_equal(saved["comparison"], compare_pressure_diagnostics(eos, energies, saved["stress_witness"]), path.name)
        stress_files.append(path.name)
    return {"audit_passed": True, "counts": counts, "frozen_inputs_checked": input_count, "pairs_checked": len(pairs),
            "refinements": refinements, "eos_checked": eos_files, "force_diagnostics_checked": force_files,
            "energy_decompositions_checked": component_files,
            "stress_diagnostics_checked": stress_files,
            "resource_accounting_checked": resources,
            "scope": "Offline consistency of selected public inputs, parsed labels and derived results; not a fresh DFT execution or authentication of private source logs",
            "scientific_accuracy_accepted": False, "fully_converged_reference": False,
            "limitations": ["Raw outputs are archived privately and identified here by hashes, not independently authenticated by this command",
                            "Public source-order geometry/force witnesses permit atom-row mapping checks; the extraction provenance still relies on private archives",
                            "A passed audit preserves any failed convergence thresholds; it does not promote them to success"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path)
    arguments = parser.parse_args()
    result = audit(arguments.experiment)
    result["audit_script_sha256"] = digest(__file__)
    if arguments.output:
        write_json(arguments.output, result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
