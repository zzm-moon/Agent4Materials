import argparse
import collections
import json
import math
import pathlib
import re

from qe_reference import digest, number, parse_output, write_json


ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z_0-9]*)\s*=\s*('[^']*'|\.[A-Za-z]+\.|[-+0-9.eEdD]+)")
NONPHYSICAL_CONTROL = {"prefix", "pseudo_dir", "outdir", "max_seconds", "restart_mode", "verbosity", "disk_io", "tstress"}


def scalar(value):
    if value.startswith("'"):
        return value[1:-1]
    if value.lower() in (".true.", ".false."):
        return value.lower() == ".true."
    return number(value)


def input_signature(text):
    if "!" in text:
        raise ValueError("This strict generated-input reader does not support comments")
    sections = {}
    matched = list(re.finditer(r"&([A-Za-z]+)\s*(.*?)^/\s*$", text, re.M | re.S))
    if [entry.group(1).upper() for entry in matched] != ["CONTROL", "SYSTEM", "ELECTRONS"]:
        raise ValueError("Expected exactly CONTROL, SYSTEM and ELECTRONS namelists")
    for entry in matched:
        body = entry.group(2)
        values = {}
        for assignment in ASSIGNMENT.finditer(body):
            key, value = assignment.groups()
            if key.lower() in values:
                raise ValueError("Duplicate namelist key")
            values[key.lower()] = scalar(value)
        if ASSIGNMENT.sub("", body).strip(" \r\n\t,"):
            raise ValueError("Unsupported or ambiguous namelist syntax")
        sections[entry.group(1).lower()] = values
    if text[:matched[0].start()].strip() or any(text[left.end():right.start()].strip() for left, right in zip(matched, matched[1:])):
        raise ValueError("Unexpected material outside namelists")
    control = sections["control"]
    system = sections["system"]
    required = {"ibrav", "nat", "ntyp", "nbnd", "ecutwfc", "ecutrho", "input_dft", "nspin", "noncolin", "lspinorb", "occupations", "smearing", "degauss", "vdw_corr"}
    if not required.issubset(system) or "conv_thr" not in sections["electrons"]:
        raise ValueError("Required explicit scientific settings are missing")
    if control.get("calculation") != "scf" or control.get("nstep") != 1:
        raise ValueError("Only actual single-point SCF inputs may form a pair")
    if control.get("tprnfor") is not True or type(control.get("tstress")) is not bool:
        raise ValueError("Force output and explicit stress-output choice required")
    if system.get("ibrav") != 0 or system.get("nat", 0) < 1 or system.get("nat") != int(system["nat"]):
        raise ValueError("Unsupported cell/atom specification")
    atoms = int(system["nat"])
    if system["ntyp"] < 1 or system["ntyp"] != int(system["ntyp"]):
        raise ValueError("Invalid species count")
    types = int(system["ntyp"])
    lines = [line.strip() for line in text[matched[-1].end():].splitlines() if line.strip()]
    expected_length = 1 + types + 1 + 3 + 1 + atoms + 1 + 1
    if len(lines) != expected_length or lines[0] != "ATOMIC_SPECIES":
        raise ValueError("Unexpected generated card structure")
    species = [line.split() for line in lines[1:1 + types]]
    cell_start = 2 + types
    if lines[cell_start - 1] != "CELL_PARAMETERS angstrom":
        raise ValueError("Expected angstrom cell")
    cell = [[number(value) for value in line.split()] for line in lines[cell_start:cell_start + 3]]
    position_start = cell_start + 4
    if lines[position_start - 1] != "ATOMIC_POSITIONS angstrom":
        raise ValueError("Expected angstrom positions")
    positions = [line.split() for line in lines[position_start:position_start + atoms]]
    if any(len(row) != 3 for row in species + cell) or any(len(row) != 4 for row in positions):
        raise ValueError("Malformed card rows")
    if lines[-2] != "K_POINTS automatic" or len(lines[-1].split()) != 6:
        raise ValueError("Expected explicit automatic mesh and offsets")
    mesh = [int(value) for value in lines[-1].split()]
    if any(value < 1 for value in mesh[:3]) or any(value not in (0, 1) for value in mesh[3:]):
        raise ValueError("Invalid k-point grid")
    labels = [row[0] for row in positions]
    if set(labels) != {row[0] for row in species} or len({row[0] for row in species}) != types:
        raise ValueError("Species/position disagreement")
    signature = {
        "namelists": {"control": {key: value for key, value in control.items() if key not in NONPHYSICAL_CONTROL},
                      "system": system, "electrons": sections["electrons"]},
        "species": [[row[0], number(row[1]), row[2]] for row in species],
        "composition": dict(collections.Counter(labels)), "cell_angstrom": cell, "k_mesh": mesh,
    }
    return {"signature": signature, "labels": labels, "output_controls": {"stress_requested": control["tstress"]},
            "positions_angstrom": [[number(value) for value in row[1:]] for row in positions]}


def load_task(archive, task_name):
    archive = pathlib.Path(archive)
    request = json.loads((archive / "request.json").read_text(encoding="utf-8"))
    results = json.loads((archive / "results.json").read_text(encoding="utf-8"))
    tasks = [entry for entry in request["tasks"] if entry["name"] == task_name]
    records = [entry for entry in results["results"] if entry["name"] == task_name]
    if len(tasks) != 1 or len(records) != 1:
        raise ValueError("Exactly one requested task and runtime record required")
    task, record = tasks[0], records[0]
    directory = archive / "tasks" / task_name
    if not re.fullmatch(r"[A-Za-z0-9_]+", task_name):
        raise ValueError("Unsafe task name")
    if digest(directory / "pw.in") != task["input_sha256"] or digest(directory / "pw.out") != record["output_sha256"]:
        raise ValueError("Frozen input/output hash mismatch")
    geometry = input_signature((directory / "pw.in").read_text(encoding="utf-8"))
    system = geometry["signature"]["namelists"]["system"]
    if system["nat"] != task["atoms"]:
        raise ValueError("Frozen request/input atom-count mismatch")
    expected_method = "pbe" if system["vdw_corr"] == "none" else "pbe_d3zero_2body" if system["vdw_corr"] == "grimme-d3" and system.get("dftd3_version") == 3 and system.get("dftd3_threebody") is False else None
    if system["input_dft"] != "PBE" or expected_method != task["method"]:
        raise ValueError("Frozen request/input method mismatch")
    parsed = parse_output((directory / "pw.out").read_text(encoding="utf-8"), record["process_returncode"], task["atoms"], task["dry_run"])
    return {"task": task_name, "input_sha256": task["input_sha256"], "output_sha256": record["output_sha256"],
            "binary_sha256": request["binary_sha256"], "pseudopotentials": request["pseudopotentials"],
            "runtime_original_status": record["status"], "current_parser_sha256": digest(pathlib.Path(__file__).with_name("qe_reference.py")),
            "elapsed_seconds": record.get("elapsed_seconds"), "geometry": geometry, "parsed": parsed}


def compare_pair(near, far, mlip_delta_ev=None):
    reasons = []
    if mlip_delta_ev is not None and (type(mlip_delta_ev) not in (int, float) or not math.isfinite(mlip_delta_ev)):
        raise ValueError("MLIP contrast must be a finite energy difference")
    for name, entry in (("near", near), ("far", far)):
        if not entry["parsed"]["accepted"] or entry["parsed"]["calculation_kind"] != "scf_single_point":
            reasons.append(name + "_not_an_accepted_scf")
        for key in ("energy_ev", "max_force_ev_per_angstrom"):
            value = entry["parsed"].get(key)
            if type(value) not in (int, float) or not math.isfinite(value):
                reasons.append(name + "_invalid_" + key)
            elif key == "max_force_ev_per_angstrom" and value < 0:
                reasons.append(name + "_negative_force_norm")
    for key in ("binary_sha256", "pseudopotentials", "current_parser_sha256"):
        if near[key] != far[key]:
            reasons.append(key + "_mismatch")
    if near["geometry"]["signature"] != far["geometry"]["signature"]:
        reasons.append("scientific_input_mismatch")
    if near["parsed"]["program_versions"] != far["parsed"]["program_versions"]:
        reasons.append("program_version_mismatch")
    if near["parsed"]["energy_convention"] != far["parsed"]["energy_convention"]:
        reasons.append("energy_convention_mismatch")
    if near["geometry"]["labels"] == far["geometry"]["labels"] and near["geometry"]["positions_angstrom"] == far["geometry"]["positions_angstrom"]:
        reasons.append("identical_geometries")
    comparison = {"accepted_pair": not reasons, "rejection_reasons": reasons,
                  "definition": "Delta E = E_far - E_near", "reference_delta_ev": None,
                  "mlip_delta_ev": mlip_delta_ev, "reference_minus_mlip_delta_ev": None,
                  "numerically_converged_reference": False, "dft_relaxed_binding_energy": False,
                  "method_checkpoint_match_confirmed": False,
                  "output_controls": {"near": near["geometry"].get("output_controls"), "far": far["geometry"].get("output_controls")},
                  "stress_comparison_available": bool(near["geometry"].get("output_controls", {}).get("stress_requested") and far["geometry"].get("output_controls", {}).get("stress_requested")),
                  "scope": "Same-composition finite-supercell single-point contrast at the exported MLIP geometries"}
    if not reasons:
        difference = far["parsed"]["energy_ev"] - near["parsed"]["energy_ev"]
        comparison.update(reference_delta_ev=difference,
                          reference_minus_mlip_delta_ev=difference - mlip_delta_ev if mlip_delta_ev is not None else None,
                          same_order_as_mlip=(difference * mlip_delta_ev > 0) if mlip_delta_ev is not None else None,
                          max_force_ev_per_angstrom=max(near["parsed"]["max_force_ev_per_angstrom"], far["parsed"]["max_force_ev_per_angstrom"]))
        for key in ("internal_energy_ev", "smearing_correction_ev", "d3_energy_ev"):
            near_value = near["parsed"].get("diagnostics", {}).get(key)
            far_value = far["parsed"].get("diagnostics", {}).get(key)
            comparison["delta_" + key] = far_value - near_value if near_value is not None and far_value is not None else None
    return comparison


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--near-archive", type=pathlib.Path, required=True)
    parser.add_argument("--near-task", required=True)
    parser.add_argument("--far-archive", type=pathlib.Path, required=True)
    parser.add_argument("--far-task", required=True)
    parser.add_argument("--mlip-delta-ev", type=float)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    near = load_task(arguments.near_archive, arguments.near_task)
    far = load_task(arguments.far_archive, arguments.far_task)
    comparison = compare_pair(near, far, arguments.mlip_delta_ev)
    write_json(arguments.output, {"near": near, "far": far, "comparison": comparison})
    return 0 if comparison["accepted_pair"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
