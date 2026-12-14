import argparse
import hashlib
import json
import math
import pathlib
import re
import xml.etree.ElementTree as ET


RY_TO_EV = 13.605693122994
BOHR_TO_ANGSTROM = 0.529177210903
FLOAT = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[EeDd][-+]?\d+)?"
MASSES = {"Ag": 107.8682, "Au": 196.966569}
PSEUDOS = {
    "Ag": {"file": "Ag.pbe-n-kjpaw_psl.1.0.0.UPF", "sha256": "1bf3b9d1ea5c878ed41c5a948ea6da200a6ff61a56263c459cc089c702bb02cb"},
    "Au": {"file": "Au.pbe-n-kjpaw_psl.1.0.0.UPF", "sha256": "66d989cca647c024b22c317231b68409c86a00568ea7c84ca96e170f6c0f0294"},
}


def number(value):
    result = float(value.replace("D", "E").replace("d", "e"))
    if not math.isfinite(result):
        raise ValueError("Non-finite numerical result")
    return result


def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    pathlib.Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_poscar(path):
    lines = pathlib.Path(path).read_text(encoding="utf-8").splitlines()
    if len(lines) < 9 or number(lines[1]) != 1.0:
        raise ValueError("Only explicit scale=1 POSCAR is supported")
    cell = [[number(item) for item in line.split()] for line in lines[2:5]]
    species = lines[5].split()
    counts = [int(item) for item in lines[6].split()]
    if len(species) != len(set(species)) or len(species) != len(counts):
        raise ValueError("Inconsistent species/counts")
    if any(item not in MASSES for item in species) or any(item < 1 for item in counts):
        raise ValueError("Unsupported species or counts")
    if lines[7].strip().lower() != "cartesian" or len(lines) != 8 + sum(counts):
        raise ValueError("Only exact Cartesian candidate exports are supported")
    positions = [[number(item) for item in line.split()] for line in lines[8:]]
    if any(len(row) != 3 for row in cell + positions):
        raise ValueError("Invalid coordinate dimensions")
    determinant = (cell[0][0] * (cell[1][1] * cell[2][2] - cell[1][2] * cell[2][1])
                   - cell[0][1] * (cell[1][0] * cell[2][2] - cell[1][2] * cell[2][0])
                   + cell[0][2] * (cell[1][0] * cell[2][1] - cell[1][1] * cell[2][0]))
    if determinant <= 0:
        raise ValueError("Invalid cell handedness/volume")
    labels = [symbol for symbol, count in zip(species, counts) for _ in range(count)]
    return {"cell": cell, "positions": positions, "labels": labels}


def validate_pseudo(path, symbol):
    if digest(path) != PSEUDOS[symbol]["sha256"]:
        raise ValueError("Pseudopotential hash mismatch")
    header = ET.parse(path).find("PP_HEADER").attrib
    expected = {"element": symbol, "pseudo_type": "PAW", "relativistic": "scalar", "has_so": "false"}
    if any(header.get(key) != value for key, value in expected.items()):
        raise ValueError("Pseudopotential header mismatch")
    if header["functional"].split() != ["SLA", "PW", "PBX", "PBC"] or number(header["z_valence"]) != 11:
        raise ValueError("Unexpected functional or valence")
    return {key: header[key] for key in ("element", "pseudo_type", "relativistic", "has_so", "functional", "z_valence", "wfc_cutoff", "rho_cutoff", "generated", "date")}


def make_input(structure, name, method, mesh, dry_run=False):
    if method not in ("pbe", "pbe_d3zero_2body"):
        raise ValueError("Method must be explicit")
    if not re.fullmatch(r"[A-Za-z0-9_]+", name) or not isinstance(mesh, int) or mesh < 1:
        raise ValueError("Invalid name or mesh")
    labels = structure["labels"]
    species = sorted(set(labels))
    if not labels or set(species) - MASSES.keys() or len(labels) != len(structure["positions"]):
        raise ValueError("Invalid species/geometry")
    bands = max(12, math.ceil(11 * len(labels) / 2 * 1.15))
    lines = ["&CONTROL", " calculation='scf',", " restart_mode='from_scratch',",
             f" prefix='{name}',", " pseudo_dir='../../pseudos',", " outdir='./scratch',",
             " tprnfor=.true., tstress=.true., disk_io='none',", " verbosity='high',",
             f" nstep={0 if dry_run else 1}, max_seconds=105,", "/", "&SYSTEM",
             f" ibrav=0, nat={len(labels)}, ntyp={len(species)}, nbnd={bands},",
             " ecutwfc=60, ecutrho=480,", " input_dft='PBE', nspin=1,",
             " noncolin=.false., lspinorb=.false.,",
             " occupations='smearing', smearing='mv', degauss=0.02,"]
    if method == "pbe_d3zero_2body":
        lines.append(" vdw_corr='grimme-d3', dftd3_version=3, dftd3_threebody=.false.,")
    else:
        lines.append(" vdw_corr='none',")
    lines += ["/", "&ELECTRONS", " conv_thr=1.0d-8, electron_maxstep=60,",
              " mixing_beta=0.3, diagonalization='david',", "/", "ATOMIC_SPECIES"]
    lines += [f"{symbol} {MASSES[symbol]} {PSEUDOS[symbol]['file']}" for symbol in species]
    lines.append("CELL_PARAMETERS angstrom")
    lines += [" ".join(f"{component:.16g}" for component in row) for row in structure["cell"]]
    lines.append("ATOMIC_POSITIONS angstrom")
    lines += [symbol + " " + " ".join(f"{component:.16g}" for component in row)
              for symbol, row in zip(labels, structure["positions"])]
    lines += ["K_POINTS automatic", f"{mesh} {mesh} {mesh} 0 0 0"]
    return "\n".join(lines) + "\n"


def parse_output(text, returncode, expected_atoms, dry_run=False):
    errors = []
    if returncode != 0:
        errors.append("nonzero_process_exit")
    if "JOB DONE." not in text:
        errors.append("missing_job_done")
    if "Error in routine" in text or "convergence NOT achieved" in text:
        errors.append("qe_error_or_unconverged")
    atoms = re.findall(r"number of atoms/cell\s*=\s*(\d+)", text)
    if len(atoms) != 1 or int(atoms[0]) != expected_atoms:
        errors.append("atom_count_mismatch")
    versions = re.findall(r"Program PWSCF\s+v\.(\S+)", text)
    if len(versions) != 1:
        errors.append("missing_or_ambiguous_program_banner")
    energy = re.findall(r"^\s*!\s+total energy\s*=\s*(" + FLOAT + r")\s+Ry", text, re.M)
    accuracy = re.findall(r"estimated scf accuracy\s*<\s*(" + FLOAT + r")\s+Ry", text)
    convergence = re.findall(r"convergence has been achieved in\s+(\d+) iterations", text)
    force_sections = re.findall(r"Forces acting on atoms \(cartesian axes, Ry/au\):[ \t]*\n\s*\n((?:[ \t]*atom[^\n]*\n)+)", text)
    force_matches = re.findall(r"atom\s+(\d+)\s+type\s+\d+\s+force\s*=\s*(" + FLOAT + r")\s+(" + FLOAT + r")\s+(" + FLOAT + r")", force_sections[0]) if len(force_sections) == 1 else []
    memory = re.findall(r"Estimated max dynamical RAM per process\s*>\s*(" + FLOAT + r")\s*(\S+)", text)
    result = {"program_versions": versions, "expected_atoms": expected_atoms, "process_returncode": returncode,
              "calculation_kind": "initialization_only" if dry_run else "scf_single_point",
              "energy_ev": None, "energy_convention": "QE total energy F=E-TS at the specified smearing", "forces_ev_per_angstrom": None, "scf_accuracy_ev": None,
              "memory_estimates_per_process": [{"value": number(value), "unit": unit} for value, unit in memory],
              "numerically_converged_reference": False, "independent_defect_validation": False}
    if dry_run:
        if energy or convergence:
            errors.append("unexpected_scf_in_dry_run")
        if not memory:
            errors.append("missing_initialization_memory_estimate")
    else:
        if len(energy) != 1 or len(convergence) != 1 or not accuracy:
            errors.append("missing_or_ambiguous_scf_result")
        if text.count("Forces acting on atoms (cartesian axes, Ry/au):") != 1 or len(force_matches) != expected_atoms or [int(row[0]) for row in force_matches] != list(range(1, expected_atoms + 1)):
            errors.append("missing_or_ambiguous_forces")
        if accuracy and number(accuracy[-1]) > 1.0e-8:
            errors.append("scf_accuracy_above_requested_threshold")
        if not errors:
            result.update(energy_ev=number(energy[0]) * RY_TO_EV,
                          forces_ev_per_angstrom=[[number(value) * RY_TO_EV / BOHR_TO_ANGSTROM for value in row[1:]] for row in force_matches],
                          scf_accuracy_ev=number(accuracy[-1]) * RY_TO_EV,
                          scf_iterations=int(convergence[0]))
            norms = [math.sqrt(sum(value * value for value in row)) for row in result["forces_ev_per_angstrom"]]
            result.update(max_force_ev_per_angstrom=max(norms),
                          rms_atomic_force_ev_per_angstrom=math.sqrt(sum(value * value for value in norms) / expected_atoms),
                          net_force_ev_per_angstrom=[sum(row[axis] for row in result["forces_ev_per_angstrom"]) for axis in range(3)])
    result["diagnostics"] = parse_diagnostics(text)
    result.update(accepted=not errors, rejection_reasons=errors)
    return result


def parse_diagnostics(text):
    diagnostics = {}
    patterns = {
        "smearing_correction_ev": (r"smearing contrib\. \(-TS\)\s*=\s*(" + FLOAT + r")\s+Ry", RY_TO_EV),
        "internal_energy_ev": (r"internal energy E=F\+TS\s*=\s*(" + FLOAT + r")\s+Ry", RY_TO_EV),
        "d3_energy_ev": (r"DFT-D3 Dispersion\s*=\s*(" + FLOAT + r")\s+Ry", RY_TO_EV),
        "pressure_kbar": (r"total\s+stress[^\n]*P=\s*(" + FLOAT + r")", 1.0),
        "irreducible_kpoints": (r"number of k points\s*=\s*(\d+)", 1.0),
        "kohn_sham_states": (r"number of Kohn-Sham states\s*=\s*(\d+)", 1.0),
        "electrons": (r"number of electrons\s*=\s*(" + FLOAT + r")", 1.0),
    }
    for key, (pattern, scale) in patterns.items():
        matches = re.findall(pattern, text)
        diagnostics[key] = number(matches[0]) * scale if len(matches) == 1 else None
    diagnostics["total_energy_convention_printed"] = "The total energy is F=E-TS" in text
    diagnostics["smearing_note"] = "Numerical Marzari-Vanderbilt smearing is not a measurement of physical ionic temperature. Do not mix F and internal E."
    return diagnostics


def prepare(repository, pseudo_dir, destination):
    if destination.exists():
        raise ValueError("Never overwrite a frozen request")
    metadata = {symbol: validate_pseudo(pseudo_dir / entry["file"], symbol) for symbol, entry in PSEUDOS.items()}
    candidate_dir = repository / "experiments/20261203/reference_candidates"
    candidates = json.loads((candidate_dir / "candidate_manifest.json").read_text(encoding="utf-8"))
    destination.mkdir(parents=True)
    tasks = []
    future = []
    for symbol, lattice in (("Ag", 4.076225760125017), ("Au", 4.108300754)):
        structure = {"cell": [[0, lattice / 2, lattice / 2], [lattice / 2, 0, lattice / 2], [lattice / 2, lattice / 2, 0]],
                     "positions": [[0, 0, 0]], "labels": [symbol]}
        for method in ("pbe", "pbe_d3zero_2body"):
            name = f"{symbol}_primitive_{method}"
            folder = destination / "tasks" / name
            folder.mkdir(parents=True)
            (folder / "pw.in").write_text(make_input(structure, name, method, 8), encoding="utf-8", newline="\n")
            tasks.append({"name": name, "atoms": 1, "method": method, "dry_run": False, "timeout_seconds": 120, "lattice_angstrom": lattice})
    for candidate in candidates["candidates"]:
        if candidate["priority"] != "first: near/far contrast":
            continue
        source = candidate_dir / candidate["file"]
        if digest(source) != candidate["sha256"]:
            raise ValueError("Candidate structure hash mismatch")
        structure = read_poscar(source)
        for method in ("pbe", "pbe_d3zero_2body"):
            name = source.stem + "_" + method
            folder = destination / "prepared_not_executed" / name
            folder.mkdir(parents=True)
            (folder / "pw.in").write_text(make_input(structure, name, method, 2), encoding="utf-8", newline="\n")
            future.append({"name": name, "atoms": len(structure["labels"]), "method": method, "status": "PREPARED_NOT_EXECUTED",
                           "source_file": candidate["file"], "source_sha256": candidate["sha256"]})
        if "shell_1" in source.stem:
            name = source.stem + "_init_only"
            folder = destination / "tasks" / name
            folder.mkdir(parents=True)
            (folder / "pw.in").write_text(make_input(structure, name, "pbe_d3zero_2body", 2, dry_run=True), encoding="utf-8", newline="\n")
            tasks.append({"name": name, "atoms": len(structure["labels"]), "method": "pbe_d3zero_2body", "dry_run": True,
                          "timeout_seconds": 120, "source_file": candidate["file"], "source_sha256": candidate["sha256"]})
    request = {"schema_version": 1, "scope": "Runtime smoke tests and large-cell initialization only",
               "max_submissions": 1, "automatic_retries": 0, "cpus": 4, "memory_gib": 16, "gpus": 0,
               "slurm_walltime_seconds": 900, "wrapper_timeout_seconds": 840,
               "max_pw_invocations": 6, "pw_invocation_timeout_seconds": 120,
               "method_identity": "New QE/PSlibrary reference, NOT matched VASP/POTCAR paper reproduction",
               "d3_selection": "Explicit zero-damping two-body branch; paper variant/checkpoint still unresolved",
               "pseudopotentials": {symbol: dict(entry, header=metadata[symbol]) for symbol, entry in PSEUDOS.items()},
               "tasks": tasks, "future_defect_single_points": future}
    write_json(destination / "request.json", request)
    return request


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", type=pathlib.Path, required=True)
    parser.add_argument("--pseudo-dir", type=pathlib.Path, required=True)
    parser.add_argument("--destination", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    print(json.dumps(prepare(arguments.repository, arguments.pseudo_dir, arguments.destination), indent=2))
