import argparse
import json
import pathlib
import re

import numpy as np

from local_eos import centered_stencil_diagnostics
from pair_evidence import load_task
from qe_reference import digest, number, write_json


NUMBER = r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[EeDd][-+]?[0-9]+)?"


def parse_stress_witness(text):
    lines = text.splitlines()
    total_indexes = [index for index, line in enumerate(lines) if re.fullmatch(r"\s*total\s+stress\s+\(Ry/bohr\*\*3\)\s+\(kbar\)\s+P=\s*" + NUMBER + r"\s*", line)]
    dispersion_indexes = [index for index, line in enumerate(lines) if re.match(r"\s*DFT-D\s+stress\s+\(kbar\)", line)]
    if len(total_indexes) != 1 or len(dispersion_indexes) != 1:
        raise ValueError("Expected exactly one total and one DFT-D stress block")
    total_index, dispersion_index = total_indexes[0], dispersion_indexes[0]
    total_rows = [line.split() for line in lines[total_index + 1:total_index + 4]]
    dispersion_rows = [re.sub(r"^\s*DFT-D\s+stress\s+\(kbar\)", "", lines[dispersion_index]).split()]
    dispersion_rows += [line.split() for line in lines[dispersion_index + 1:dispersion_index + 3]]
    if len(total_rows) != 3 or len(dispersion_rows) != 3 or any(len(row) != 6 for row in total_rows) or any(len(row) != 3 for row in dispersion_rows):
        raise ValueError("Incomplete stress matrix")
    if any(not re.fullmatch(NUMBER, value) for row in total_rows + dispersion_rows for value in row):
        raise ValueError("Non-numeric or nonfinite stress value")
    total = np.array([[number(value) for value in row[3:]] for row in total_rows])
    dispersion = np.array([[number(value) for value in row] for row in dispersion_rows])
    pressure = number(lines[total_index].split("P=")[1].strip())
    if not np.allclose(total, total.T, rtol=0, atol=.01) or not np.allclose(dispersion, dispersion.T, rtol=0, atol=.01):
        raise ValueError("Printed stress matrix is not symmetric")
    if abs(np.trace(total)/3 - pressure) > .011:
        raise ValueError("Printed pressure does not match total stress trace")
    return {"total_stress_kbar": total.tolist(), "d3_stress_kbar": dispersion.tolist(),
            "total_pressure_gpa": float(pressure/10), "d3_pressure_gpa": float(np.trace(dispersion)/30),
            "source_excerpt": "\n".join(lines[total_index:total_index+4] + [""] + lines[dispersion_index:dispersion_index+3]),
            "source_lines_one_based": [[total_index+1, total_index+4], [dispersion_index+1, dispersion_index+3]],
            "stress_print_resolution_kbar": .01,
            "scope": "Version-specific printed total and DFT-D component stress; D3 interpretation requires the explicitly checked input method"}


def compare_pressure_diagnostics(eos, dispersion_energies, witness):
    volumes = [point["volume_angstrom3_per_atom"] for point in eos["points"]]
    energies = [point["energy_ev_per_atom"] for point in eos["points"]]
    if len(dispersion_energies) != 5 or any(type(value) not in (int, float) or not np.isfinite(value) for value in dispersion_energies):
        raise ValueError("Five finite D3 energies required")
    reparsed = parse_stress_witness(witness["source_excerpt"])
    for key in ("total_stress_kbar", "d3_stress_kbar", "total_pressure_gpa", "d3_pressure_gpa"):
        if reparsed[key] != witness[key]:
            raise ValueError("Stress witness does not match its exact printed excerpt")
    total = centered_stencil_diagnostics(volumes, energies)
    dispersion = centered_stencil_diagnostics(volumes, dispersion_energies)
    total_difference = total["five_point_pressure_gpa"] - witness["total_pressure_gpa"]
    d3_difference = dispersion["five_point_pressure_gpa"] - witness["d3_pressure_gpa"]
    return {"total_three_point_pressure_gpa": total["three_point_pressure_gpa"],
            "total_five_point_pressure_gpa": total["five_point_pressure_gpa"],
            "d3_five_point_pressure_gpa": dispersion["five_point_pressure_gpa"],
            "total_five_point_minus_printed_gpa": total_difference,
            "d3_five_point_minus_printed_gpa": d3_difference,
            "non_d3_remainder_pressure_difference_gpa": total_difference - d3_difference,
            "new_scf_calls": 0, "numerical_convergence_validated": False,
            "interpretation": "Diagnostic separation only. A five-point stencil reduces leading finite-step effects for a smooth curve but does not prove convergence. The residual non-D3 difference is not uniquely attributable to basis, grid, smearing or any other cause."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--central-archive", type=pathlib.Path, required=True)
    parser.add_argument("--experiment", type=pathlib.Path, required=True)
    parser.add_argument("--symbol", choices=("Ag", "Au"), required=True)
    arguments = parser.parse_args()
    root, symbol = arguments.experiment, arguments.symbol
    eos_path = root / (symbol.lower() + "_local_eos.json")
    eos = json.loads(eos_path.read_text(encoding="utf-8"))
    task = symbol + "_cut80_k16_sigma02"
    central = load_task(arguments.central_archive, task)
    system = central["geometry"]["signature"]["namelists"]["system"]
    if not central["parsed"]["accepted"] or system["vdw_corr"] != "grimme-d3" or system["dftd3_version"] != 3 or system["dftd3_threebody"] is not False:
        raise ValueError("Accepted explicit D3-zero two-body central SCF required")
    output = arguments.central_archive / "tasks" / task / "pw.out"
    witness = parse_stress_witness(output.read_text(encoding="utf-8"))
    energies = []
    for point in eos["points"]:
        labels = [json.loads(path.read_text(encoding="utf-8")) for path in (root/"labels").glob("*.json")]
        selected = [label for label in labels if label["task"] == point["task"] and label["input_sha256"] == point["input_sha256"]]
        if len(selected) != 1 or selected[0]["source_output_sha256"] != point["output_sha256"]:
            raise ValueError("EOS/D3 source identity mismatch")
        energies.append(selected[0]["parsed"]["diagnostics"]["d3_energy_ev"])
    result = {"symbol": symbol, "central_task": task, "central_output_sha256": digest(output),
              "eos_sha256": digest(eos_path), "dispersion_energies_ev": energies, "stress_witness": witness,
              "comparison": compare_pressure_diagnostics(eos, energies, witness), "script_sha256": digest(__file__)}
    write_json(root / (symbol.lower() + "_stress_diagnostics.json"), result)
    print(json.dumps(result["comparison"], indent=2))


if __name__ == "__main__":
    main()
