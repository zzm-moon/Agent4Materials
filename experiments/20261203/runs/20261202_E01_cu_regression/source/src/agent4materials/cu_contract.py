"""Portable scientific contract; numerical checks are not accuracy proof."""

from __future__ import annotations

import hashlib
import json
import math
from numbers import Integral
from pathlib import Path


MODEL_SHA256 = "ca4f6bf253998012e41d3a2d33c5d0d27ee9ba1a374ec520027bb6d899d3d0b5"
MODEL_CARD = "https://github.com/deepmodeling/AIS-Square/blob/27b91fc56c9897c7867b0613b258b2e3bfa4cbd3/models/Cu-dpgen-model/readme.md"
OPERATION = "cu_static_elastic_v1"
UNITS = {"energy": "eV", "length": "angstrom", "force": "eV/angstrom", "stress": "GPa"}
REFERENCE = {"temperature_k": 0, "vacancy_cell": "fixed", "chemical_potential": "same_cell_perfect_bulk_energy_per_atom"}
PROTOCOL = {
    "lattice_angstrom": 3.6346701787868265, "repeats": 2, "seed": 20261202,
    "perturbation_angstrom": 0.02, "force_tolerance": 0.0001,
    "pressure_tolerance_gpa": 0.01, "strain_steps": [0.002, 0.001, 0.0005],
    "elastic_step_tolerance_gpa": 0.5, "elastic_symmetry_tolerance_gpa": 0.5,
    "energy_stress_tolerance_gpa": 0.5, "max_iterations": 200, "max_evaluations": 240,
}
LITERATURE = {
    "source": "https://arxiv.org/html/1910.12690v1", "location": "Table 2, DFT column",
    "dft_gpa": {"C11": 171.74, "C12": 118.91, "C44": 81.59},
    "training_disjoint": "unknown", "accuracy_acceptance_threshold": None,
}
SOURCE_FILES = [
    "src/agent4materials/cu_contract.py", "cu-mlip/tools/cu_worker.py",
    "cu-mlip/reproduction/executed/materials_core.py",
    "cu-mlip/reproduction/executed/legacy_adapter.py",
    "cu-mlip/reproduction/executed/legacy_adapter_v2_candidate.py",
]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resolve_model_identity(model_sha256, ntypes, type_map_raw):
    """Resolve type 0 only for this audited weight file, never from geometry."""
    if model_sha256 != MODEL_SHA256:
        raise ValueError("Model identity mismatch: element mapping requires audited weights")
    if isinstance(ntypes, bool) or not isinstance(ntypes, Integral) or ntypes != 1:
        raise ValueError("Audited Cu model must have exactly one atomic type")
    if not isinstance(type_map_raw, list) or type_map_raw not in ([], ["Cu"]):
        raise ValueError("Model element mapping is not compatible with audited Cu provenance")
    basis = ("hash-locked official Cu model card plus one type; graph has no element labels"
             if not type_map_raw else
             "explicit graph type_map matches hash-locked official Cu model card")
    return {"model_sha256": model_sha256, "model_ntypes": int(ntypes),
            "model_type_map_raw": list(type_map_raw), "model_type_map": ["Cu"],
            "type_assignment_basis": basis, "model_card": MODEL_CARD}


def read_json(path):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key: " + key)
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError("Nonfinite JSON number: " + value)

    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_pairs, parse_constant=reject_constant)


def save_json(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_task(task):
    required = {"name", "system", "stage", "temperature_k", "max_cpu_hours", "operation", "cpus", "walltime_seconds", "max_retries"}
    if not isinstance(task, dict) or required - task.keys() or task.keys() - (required | {"question", "notes"}):
        raise ValueError("Task keys must match the documented Cu schema")
    name = task["name"]
    if not isinstance(name, str) or not name or len(name) > 80 or any(character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for character in name):
        raise ValueError("Unsafe task name")
    if task["system"] != "Cu" or task["operation"] != OPERATION:
        raise ValueError("Only the audited Cu model and operation are supported")
    if type(task["stage"]) is not int or task["stage"] != 0:
        raise ValueError("No automatic materials-stage escalation")
    if not finite_number(task["temperature_k"]) or task["temperature_k"] != 0:
        raise ValueError("Static tool cannot represent finite-temperature MD")
    if type(task["cpus"]) is not int or not 1 <= task["cpus"] <= 2:
        raise ValueError("CPU allocation must be 1 or 2")
    if type(task["walltime_seconds"]) is not int or not 60 <= task["walltime_seconds"] <= 600:
        raise ValueError("Walltime must be 60..600 seconds")
    if type(task["max_retries"]) is not int or task["max_retries"] != 0:
        raise ValueError("Automatic retries are not supported")
    hours = task["max_cpu_hours"]
    if not finite_number(hours) or hours <= 0 or task["cpus"] * task["walltime_seconds"] > hours * 3600:
        raise ValueError("CPU-hours cannot cover requested walltime")
    for key in ("question", "notes"):
        if key in task and not isinstance(task[key], str):
            raise ValueError(key + " must be text")


def make_request(task, repository):
    validate_task(task)
    return {"schema_version": 1, "task": task, "protocol": PROTOCOL,
            "model_sha256": MODEL_SHA256, "units": UNITS, "reference_state": REFERENCE,
            "literature": LITERATURE,
            "source_sha256": {name: file_digest(Path(repository) / name) for name in SOURCE_FILES}}


def validate_request(request, repository=None):
    validate_task(request["task"])
    for key, expected in (("schema_version", 1), ("protocol", PROTOCOL), ("model_sha256", MODEL_SHA256), ("units", UNITS), ("reference_state", REFERENCE), ("literature", LITERATURE)):
        if request[key] != expected:
            raise ValueError("Immutable contract changed: " + key)
    sources = request["source_sha256"]
    if set(sources) != set(SOURCE_FILES) or any(not isinstance(value, str) or len(value) != 64 or any(character not in "0123456789abcdef" for character in value) for value in sources.values()):
        raise ValueError("Incomplete source identity")
    if repository is not None:
        for name, expected in sources.items():
            if file_digest(Path(repository) / name) != expected:
                raise ValueError("Source identity changed: " + name)
    digest(request)


def norm(vector):
    if not isinstance(vector, list) or len(vector) != 3 or not all(finite_number(value) for value in vector):
        raise ValueError("Invalid vector")
    return math.sqrt(sum(value * value for value in vector))


def elastic_analysis(elastic):
    steps = elastic["steps"]
    if [item["strain"] for item in steps] != PROTOCOL["strain_steps"]:
        raise ValueError("Incomplete strain convergence series")
    for item in steps:
        tensor = item["tensor_gpa"]
        energy = item["energy_diagonal_gpa"]
        if len(tensor) != 6 or any(len(row) != 6 or not all(finite_number(value) for value in row) for row in tensor):
            raise ValueError("Invalid 6x6 elastic tensor")
        if len(energy) != 6 or not all(finite_number(value) for value in energy):
            raise ValueError("Invalid energy curvature")
    tensor = steps[-1]["tensor_gpa"]
    previous = steps[-2]["tensor_gpa"]
    constants = {
        "C11": sum(tensor[index][index] for index in range(3)) / 3,
        "C12": sum(tensor[row][column] for row in range(3) for column in range(3) if row != column) / 6,
        "C44": sum(tensor[index][index] for index in range(3, 6)) / 3,
    }
    cubic = [[0.0] * 6 for _ in range(6)]
    for row in range(6):
        for column in range(6):
            if row < 3 and column < 3:
                cubic[row][column] = constants["C11"] if row == column else constants["C12"]
            elif row == column:
                cubic[row][column] = constants["C44"]
    step_error = max(abs(tensor[row][column] - previous[row][column]) for row in range(6) for column in range(6))
    symmetry_error = max(abs(tensor[row][column] - cubic[row][column]) for row in range(6) for column in range(6))
    energy_error = max(abs(item["tensor_gpa"][index][index] - item["energy_diagonal_gpa"][index]) for item in steps for index in range(6))
    checks = {
        "elastic_step_convergence": step_error <= PROTOCOL["elastic_step_tolerance_gpa"],
        "cubic_tensor_symmetry": symmetry_error <= PROTOCOL["elastic_symmetry_tolerance_gpa"],
        "energy_stress_agreement": energy_error <= PROTOCOL["energy_stress_tolerance_gpa"],
        "cubic_born_stability": constants["C11"] > constants["C12"] and constants["C11"] + 2 * constants["C12"] > 0 and constants["C44"] > 0,
    }
    comparisons = {name: {"model_gpa": value, "literature_dft_gpa": LITERATURE["dft_gpa"][name],
                          "relative_error_percent": 100 * (value / LITERATURE["dft_gpa"][name] - 1)} for name, value in constants.items()}
    return {"checks": checks, "constants_gpa": constants, "step_error_gpa": step_error,
            "cubic_error_gpa": symmetry_error, "energy_stress_error_gpa": energy_error,
            "literature_comparison": comparisons}


def elastic_from_samples(samples):
    volume = samples["volume_a3"]
    energy = samples["equilibrium_energy_ev"]
    if not finite_number(volume) or volume <= 0 or not finite_number(energy):
        raise ValueError("Invalid elastic reference energy/volume")
    indexed = {}
    for item in samples["measurements"]:
        mode, strain = item["mode"], item["strain"]
        if type(mode) is not int or not 0 <= mode < 6 or not finite_number(strain):
            raise ValueError("Invalid strain mode")
        if (mode, strain) in indexed:
            raise ValueError("Duplicate strain sample")
        if len(item["stress_gpa"]) != 6 or not all(finite_number(value) for value in item["stress_gpa"]):
            raise ValueError("Invalid stress vector")
        if not finite_number(item["energy_ev"]) or not finite_number(item["max_force"]) or item["max_force"] < 0:
            raise ValueError("Invalid elastic sample")
        indexed[mode, strain] = item
    expected = {(mode, sign * strain) for mode in range(6) for sign in (-1, 1) for strain in PROTOCOL["strain_steps"]}
    if set(indexed) != expected:
        raise ValueError("Missing or extra strain samples")
    steps = []
    for strain in PROTOCOL["strain_steps"]:
        tensor = [[0.0] * 6 for _ in range(6)]
        curvature = []
        for mode in range(6):
            positive, negative = indexed[mode, strain], indexed[mode, -strain]
            for component in range(6):
                tensor[component][mode] = (positive["stress_gpa"][component] - negative["stress_gpa"][component]) / (2 * strain)
            curvature.append((positive["energy_ev"] + negative["energy_ev"] - 2 * energy) / (volume * strain ** 2) * 160.2176634)
        steps.append({"strain": strain, "tensor_gpa": tensor, "energy_diagonal_gpa": curvature})
    return {"steps": steps, "reference_pressure_gpa": samples["reference_pressure_gpa"],
            "max_force_ev_per_angstrom": max(item["max_force"] for item in indexed.values())}


def review_result(request, result, directory):
    checks = {}
    analysis = {}
    try:
        validate_request(request)
        digest(result)
        checks["completed"] = result["status"] == "completed"
        checks["request_identity"] = result["request_sha256"] == digest(request)
        identity = resolve_model_identity(result["model_sha256"], result["model_ntypes"], result["model_type_map_raw"])
        checks["model_identity"] = all(result[key] == value for key, value in identity.items())
        checks["source_identity"] = result["source_sha256"] == request["source_sha256"]
        checks["units_and_reference"] = result["units"] == UNITS and result["reference_state"] == REFERENCE
        checks["resource_budget"] = type(result["evaluations"]) is int and 0 < result["evaluations"] <= PROTOCOL["max_evaluations"] and finite_number(result["elapsed_seconds"]) and 0 <= result["elapsed_seconds"] <= request["task"]["walltime_seconds"]
        artifacts = result["artifacts_sha256"]
        required = {"bulk_final.json", "vacancy_final.json", "elastic_samples.json", "evaluation_log.jsonl"}
        if not required <= artifacts.keys():
            raise ValueError("Required artifacts missing")
        root = Path(directory).resolve()
        for name, expected in artifacts.items():
            path = (root / name).resolve()
            if not path.is_relative_to(root) or not path.is_file() or file_digest(path) != expected:
                raise ValueError("Artifact path or hash mismatch: " + name)
        checks["artifact_integrity"] = True
        reconstructed = elastic_from_samples(read_json(root / "elastic_samples.json"))
        checks["elastic_raw_sample_agreement"] = reconstructed == result["elastic"]
        for label, atom_count in (("bulk", 32), ("vacancy", 31)):
            item = result[label]
            structure = read_json(root / (label + "_final.json"))
            positions = structure["positions_angstrom"]
            if structure["element"] != "Cu" or structure["pbc"] != [True, True, True] or len(positions) != atom_count:
                raise ValueError("Invalid final structure")
            for vector in positions + structure["cell_angstrom"]:
                norm(vector)
            side = PROTOCOL["lattice_angstrom"] * PROTOCOL["repeats"]
            expected_cell = [[side if row == column else 0.0 for column in range(3)] for row in range(3)]
            checks[label + "_cell"] = structure["cell_angstrom"] == expected_cell
            separations = []
            for first in range(atom_count):
                for second in range(first):
                    delta = [positions[first][axis] - positions[second][axis] for axis in range(3)]
                    separations.append(norm([value - side * round(value / side) for value in delta]))
            checks[label + "_no_overlapping_atoms"] = min(separations) > 0.5
            forces = item["forces_ev_per_angstrom"]
            if len(forces) != atom_count:
                raise ValueError("Force count mismatch")
            checks[label + "_force"] = max(norm(vector) for vector in forces) <= PROTOCOL["force_tolerance"]
            checks[label + "_atoms"] = type(item["atoms"]) is int and item["atoms"] == atom_count
            checks[label + "_energy"] = finite_number(item["energy_ev"])
            optimizer = item["optimizer"]
            checks[label + "_optimizer"] = optimizer["success"] is True and type(optimizer["iterations"]) is int and 0 <= optimizer["iterations"] < PROTOCOL["max_iterations"]
        formation = result["vacancy"]["energy_ev"] - 31 / 32 * result["bulk"]["energy_ev"]
        checks["vacancy_reference_arithmetic"] = finite_number(result["vacancy_formation_ev"]) and abs(formation - result["vacancy_formation_ev"]) < 1e-9
        pressure = result["elastic"]["reference_pressure_gpa"]
        checks["equilibrium_pressure"] = finite_number(pressure) and abs(pressure) <= PROTOCOL["pressure_tolerance_gpa"]
        strain_force = result["elastic"]["max_force_ev_per_angstrom"]
        checks["strained_crystal_force"] = finite_number(strain_force) and 0 <= strain_force <= PROTOCOL["force_tolerance"]
        analysis = elastic_analysis(result["elastic"])
        checks.update(analysis["checks"])
    except (KeyError, TypeError, ValueError, OSError, OverflowError, IndexError, AttributeError) as error:
        checks["valid_complete_evidence"] = False
        analysis["error"] = str(error)
    passed = bool(checks) and all(value is True for value in checks.values())
    return {"status": "numerical_checks_pass" if passed else "rejected", "checks": checks, "analysis": analysis,
            "advance": "no", "independent_validation": "literature_comparison_only_not_new_DFT",
            "training_disjoint": "unknown", "reason": "Numerical acceptance is not transferable accuracy; human review required."}
