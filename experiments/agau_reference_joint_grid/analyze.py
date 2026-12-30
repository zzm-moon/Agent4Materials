"""Strict, fixed-geometry k-grid/smearing comparison; no model accuracy claim."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dft-reference"))
from qe_reference import parse_output, RY_TO_EV

CASES = {"P21": (6, .02), "P25": (7, .02), "P27": (6, .01), "P28": (7, .01)}
EDGES = {"grid_at_sigma002": ("P21", "P25"), "grid_at_sigma001": ("P27", "P28"),
         "smearing_at_k6": ("P21", "P27"), "smearing_at_k7": ("P25", "P28")}
ENERGY_TARGET_MEV = 2.0
FORCE_TARGET = .005
EXPECTED_BINARY = "1c84b196905ec77ff804fd83ddc83bdbd5ee5a59a9c0f47b2c1a947bb458f400"
EXPECTED_PSEUDOS = {"Ag": "1bf3b9d1ea5c878ed41c5a948ea6da200a6ff61a56263c459cc089c702bb02cb",
                    "Au": "66d989cca647c024b22c317231b68409c86a00568ea7c84ca96e170f6c0f0294"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def normalized_input(text):
    text, time_count = re.subn(r"max_seconds=\d+", "max_seconds=TIME", text)
    text, sigma_count = re.subn(r"degauss=0\.0[12](?!\d)", "degauss=SIGMA", text)
    text, grid_count = re.subn(r"K_POINTS automatic\s+[678] [678] [678] 0 0 0", "K_POINTS automatic GRID", text)
    if (time_count, sigma_count, grid_count) != (1, 1, 1):
        raise ValueError("Unexpected time/smearing/grid fields")
    return text


def read_case(stage, directory, settings=None):
    directory = Path(directory)
    request = json.loads((directory / "request.json").read_text(encoding="utf-8-sig"))
    results = json.loads((directory / "results.json").read_text(encoding="utf-8-sig"))
    grid, sigma = CASES[stage] if settings is None else settings
    if results.get("status") != "COMPLETE" or len(results.get("results", [])) != 2:
        raise ValueError("Incomplete near/far pair")
    if request["cpus"] != 16 or request["kpoint_grid"] != [grid]*3+[0]*3 or request["smearing_width_ry"] != sigma:
        raise ValueError("Request disagrees with frozen matrix")
    if request["binary_sha256"] != EXPECTED_BINARY:
        raise ValueError("Unexpected executable identity")
    pseudos = {symbol: entry["sha256"] for symbol, entry in request["pseudopotentials"].items()}
    if pseudos != EXPECTED_PSEUDOS:
        raise ValueError("Unexpected pseudopotentials")
    rows = {}
    identities = {}
    for kind in ("near", "far"):
        tasks = [task for task in request["tasks"] if task["name"].startswith("Ag_"+kind+"_")]
        if len(tasks) != 1:
            raise ValueError("Ambiguous task identity")
        task = tasks[0]
        recorded = [row for row in results["results"] if row["name"] == task["name"]]
        if len(recorded) != 1:
            raise ValueError("Missing or ambiguous result")
        record = recorded[0]
        if record.get("accepted") is not True or record.get("process_returncode") != 0:
            raise ValueError("Rejected solver result")
        folder = directory / "tasks" / task["name"]
        inp, out = folder / "pw.in", folder / "pw.out"
        if sha(inp) != task["input_sha256"] or sha(out) != record["output_sha256"]:
            raise ValueError("Input/output byte identity mismatch")
        text = inp.read_text()
        if not re.search(rf"K_POINTS automatic\s+{grid} {grid} {grid} 0 0 0", text) or f"degauss={sigma}" not in text:
            raise ValueError("Input file does not match declared numerical settings")
        if "nat=31" not in text or "conv_thr=1.0d-10" not in text or task["atoms"] != 31:
            raise ValueError("Atom count or SCF target changed")
        output_text = out.read_text(errors="strict")
        mpi_counts = re.findall(r"Parallel version \(MPI\), running on\s+(\d+) processors", output_text)
        if mpi_counts != ["16"]:
            raise ValueError("Raw solver output does not confirm 16 MPI ranks")
        parsed = parse_output(output_text, record["process_returncode"], 31)
        if not parsed["accepted"] or parsed["program_versions"] != ["7.3.1"]:
            raise ValueError("Raw output rejected by independent reparse")
        if not finite(parsed["scf_accuracy_ev"]) or not 0 <= parsed["scf_accuracy_ev"] <= RY_TO_EV * 1e-10:
            raise ValueError("SCF does not meet strict frozen threshold")
        if not finite(record.get("energy_ev")) or abs(parsed["energy_ev"] - record["energy_ev"]) > 1e-8:
            raise ValueError("Raw energy disagrees with result receipt")
        normalized = normalized_input(text)
        identities[kind] = hashlib.sha256(normalized.encode()).hexdigest()
        rows[kind] = dict(F_ev=parsed["energy_ev"], internal_E_ev=parsed["diagnostics"]["internal_energy_ev"],
                          minus_TS_ev=parsed["diagnostics"]["smearing_correction_ev"],
                          forces_ev_A=parsed["forces_ev_per_angstrom"], strict_scf_accuracy_ry=parsed["scf_accuracy_ev"]/RY_TO_EV,
                          input_sha256=sha(inp), output_sha256=sha(out))
    return dict(grid=grid, sigma_ry=sigma, mpi_ranks=16, binary_sha256=EXPECTED_BINARY,
                pseudo_sha256=pseudos, normalized_input_sha256=identities, rows=rows,
                request_sha256=sha(directory / "request.json"), results_sha256=sha(directory / "results.json"))


def analyze(matrix):
    if set(matrix) != set(CASES):
        raise ValueError("Four complete corners required; partial pairs cannot pass")
    for stage, (grid, sigma) in CASES.items():
        case = matrix[stage]
        if (case["grid"], case["sigma_ry"], case["mpi_ranks"]) != (grid, sigma, 16):
            raise ValueError("Wrong matrix corner")
        if case["binary_sha256"] != EXPECTED_BINARY or case["pseudo_sha256"] != EXPECTED_PSEUDOS:
            raise ValueError("Software or pseudo identity changed")
        if case["normalized_input_sha256"] != matrix["P21"]["normalized_input_sha256"]:
            raise ValueError("Physical inputs differ beyond grid, sigma, runtime")
        if set(case["rows"]) != {"near", "far"}:
            raise ValueError("Exactly one near and one far geometry required")
        for row in case["rows"].values():
            if not all(finite(row.get(key)) for key in ("F_ev", "internal_E_ev", "minus_TS_ev", "strict_scf_accuracy_ry")):
                raise ValueError("Missing or nonfinite scalar")
            if not 0 <= row["strict_scf_accuracy_ry"] <= 1e-10:
                raise ValueError("Unconverged SCF")
            if abs(row["F_ev"]-row["internal_E_ev"]-row["minus_TS_ev"]) > 1e-6:
                raise ValueError("F/internal-E/smearing convention mismatch")
            forces = row["forces_ev_A"]
            if len(forces) != 31 or any(len(vector) != 3 or not all(finite(value) for value in vector) for vector in forces):
                raise ValueError("Forces must be finite ordered 31x3 components")
    pairs = {stage:{key:1000*(case["rows"]["far"][key]-case["rows"]["near"][key])
                    for key in ("F_ev", "internal_E_ev", "minus_TS_ev")} for stage,case in matrix.items()}
    edges = {}
    for name,(first,last) in EDGES.items():
        energy = pairs[last]["F_ev"] - pairs[first]["F_ev"]
        changes = {}
        worst_components = {}
        for kind in ("near", "far"):
            first_force = matrix[first]["rows"][kind]["forces_ev_A"]
            last_force = matrix[last]["rows"][kind]["forces_ev_A"]
            values = [abs(last_force[atom][axis]-first_force[atom][axis]) for atom in range(31) for axis in range(3)]
            changes[kind] = max(values)
            worst_components[kind] = [dict(atom_1based=atom+1,axis="xyz"[axis],
                                          first_ev_A=first_force[atom][axis],last_ev_A=last_force[atom][axis])
                                      for atom in range(31) for axis in range(3)
                                      if abs(abs(last_force[atom][axis]-first_force[atom][axis])-changes[kind]) < 1e-12]
        energy_pass = abs(energy) <= ENERGY_TARGET_MEV
        force_pass = all(value <= FORCE_TARGET for value in changes.values())
        edges[name] = dict(first=first,last=last,delta_F_change_meV=energy,
                           max_force_component_change_ev_A=changes,energy_pass=energy_pass,
                           force_pass=force_pass,joint_pass=energy_pass and force_pass,
                           worst_components=worst_components,
                           internal_E_change_meV=pairs[last]["internal_E_ev"]-pairs[first]["internal_E_ev"],
                           minus_TS_change_meV=pairs[last]["minus_TS_ev"]-pairs[first]["minus_TS_ev"])
    passed = all(edge["joint_pass"] for edge in edges.values())
    return dict(status="LOCAL_SENSITIVITY_PASSED_NOT_ACCURACY" if passed else "LOCAL_SENSITIVITY_FAILED",
                pair_values_meV=pairs,edges=edges,all_local_targets_passed=passed,
                interaction_meV=(pairs["P28"]["F_ev"]-pairs["P27"]["F_ev"])-(pairs["P25"]["F_ev"]-pairs["P21"]["F_ev"]),
                targets=dict(energy_change_meV=ENERGY_TARGET_MEV,force_component_change_ev_A=FORCE_TARGET),
                independent_geometries_added=0,numerically_converged_reference=False,model_accuracy_certified=False,
                limitations=["Two reused geometries, not independent holdout structures.",
                             "F is finite-smearing electronic energy, not certified zero-temperature formation energy.",
                             "Even all four edges passing would not establish cell-size/cutoff/smearing-limit convergence.",
                             "No training or new material discovery; failed edges are retained."])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for stage in CASES:
        parser.add_argument("--"+stage.lower(), required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    matrix = {stage:read_case(stage,getattr(args,stage.lower())) for stage in CASES}
    summary = analyze(matrix)
    args.output.mkdir(exist_ok=True,parents=True)
    for name,payload in [("verified_matrix.json",matrix),("comparison.json",summary)]:
        (args.output / name).write_text(json.dumps(payload,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(summary,indent=2))
