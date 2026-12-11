import argparse
import json
import pathlib
import re

from pair_evidence import load_task
from qe_reference import FLOAT, digest, number, write_json


def numeric_block(lines, start):
    values = []
    while start < len(lines):
        stripped = lines[start].strip()
        if not stripped:
            start += 1
            continue
        fields = stripped.split()
        if not all(re.fullmatch(FLOAT, field) for field in fields):
            break
        values.extend(number(field) for field in fields)
        start += 1
    return values, start


def inspect_bands(text):
    counts = re.findall(r"number of Kohn-Sham states\s*=\s*(\d+)", text)
    meshes = re.findall(r"number of k points\s*=\s*(\d+)", text)
    fermi_values = re.findall(r"the Fermi energy is\s*(" + FLOAT + r")\s*ev", text)
    if len(counts) != 1 or len(meshes) != 1 or len(fermi_values) != 1:
        raise ValueError("One final nonspin-polarized spectrum identity is required")
    bands, points, fermi = int(counts[0]), int(meshes[0]), number(fermi_values[0])
    lines = text.splitlines()
    records = []
    for index, line in enumerate(lines):
        match = re.search(r"\(\s*(\d+) PWs\)\s+bands \(ev\):", line)
        if not match:
            continue
        energies, next_line = numeric_block(lines, index + 1)
        if next_line >= len(lines) or lines[next_line].strip() != "occupation numbers":
            raise ValueError("Printed occupations are missing")
        occupations, unused = numeric_block(lines, next_line + 1)
        if len(energies) != bands or len(occupations) != bands or any(after < before for before, after in zip(energies, energies[1:])):
            raise ValueError("Incomplete or unordered printed band block")
        records.append({"irreducible_k_index": len(records) + 1, "plane_waves": int(match.group(1)),
                        "highest_computed_energy_ev": energies[-1], "highest_band_minus_fermi_ev": energies[-1] - fermi,
                        "last_band_printed_occupation": occupations[-1],
                        "max_absolute_last_three_printed_occupations": max(abs(value) for value in occupations[-3:]),
                        "min_printed_occupation": min(occupations), "max_printed_occupation": max(occupations)})
    if len(records) != points or not records:
        raise ValueError("Printed spectrum does not cover every irreducible k point")
    return {"bands": bands, "irreducible_kpoints": points, "fermi_energy_ev": fermi, "per_kpoint": records,
            "minimum_top_band_headroom_ev": min(record["highest_band_minus_fermi_ev"] for record in records),
            "max_absolute_printed_last_three_occupations": max(record["max_absolute_last_three_printed_occupations"] for record in records),
            "all_last_three_occupations_printed_zero": all(record["max_absolute_last_three_printed_occupations"] == 0 for record in records),
            "numerical_band_count_convergence_validated": False,
            "limitations": ["Four-decimal printed occupation zeros are not exact mathematical zeros",
                            "Marzari-Vanderbilt values here are numerical occupation outputs, not Fermi-Dirac thermal populations",
                            "Headroom is a diagnostic only; no independent nbnd refinement was run"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=pathlib.Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    reference = load_task(arguments.archive, arguments.task)
    if not reference["parsed"]["accepted"]:
        raise ValueError("Only accepted single-point outputs may supply a final spectrum")
    system = reference["geometry"]["signature"]["namelists"]["system"]
    if system["nspin"] != 1 or system["noncolin"] or system["lspinorb"]:
        raise ValueError("This spectrum diagnostic is limited to the audited nonmagnetic scalar-relativistic inputs")
    result = inspect_bands((arguments.archive / "tasks" / arguments.task / "pw.out").read_text(encoding="utf-8"))
    result.update(task=arguments.task, input_sha256=reference["input_sha256"], output_sha256=reference["output_sha256"],
                  script_sha256=digest(__file__))
    write_json(arguments.output, result)
    print(json.dumps({key: value for key, value in result.items() if key != "per_kpoint"}, indent=2))


if __name__ == "__main__":
    main()
