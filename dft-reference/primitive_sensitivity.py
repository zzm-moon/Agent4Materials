import argparse
import csv
import json
import pathlib

from qe_reference import write_json


CONTRASTS = [
    ("k8_to_k12_cut60_sigma02", "primitive_pbe_d3zero_2body", "cut60_k12_sigma02", "k-grid refinement"),
    ("k12_to_k16_cut60_sigma02", "cut60_k12_sigma02", "cut60_k16_sigma02", "k-grid refinement"),
    ("k12_to_k16_cut80_sigma02", "cut80_k12_sigma02", "cut80_k16_sigma02", "k-grid refinement"),
    ("cut60_to_cut80_k16_sigma02", "cut60_k16_sigma02", "cut80_k16_sigma02", "joint wavefunction/density cutoff refinement"),
    ("sigma02_to_sigma01_cut60_k16", "cut60_k16_sigma02", "cut60_k16_sigma01", "smearing sensitivity"),
    ("sigma02_to_sigma01_cut80_k16", "cut80_k16_sigma02", "cut80_k16_sigma01", "smearing sensitivity"),
]


def analyze(rows):
    lookup = {row["task"]: row for row in rows if int(row["atoms"]) == 1}
    results = []
    for symbol in ("Ag", "Au"):
        for name, left, right, kind in CONTRASTS:
            before = lookup.get(symbol + "_" + left)
            after = lookup.get(symbol + "_" + right)
            if before is None or after is None:
                continue
            results.append({"element": symbol, "contrast": name, "kind": kind,
                            "before_task": before["task"], "after_task": after["task"],
                            "delta_F_mev_per_atom": (float(after["energy_ev"]) - float(before["energy_ev"])) * 1000,
                            "delta_pressure_gpa": (float(after["pressure_kbar"]) - float(before["pressure_kbar"])) / 10,
                            "defect_delta_convergence_test": False})
    return {"scope": "Single-atom primitive cells at fixed geometry; sensitivity, not a defect error bound", "contrasts": results,
            "caveat": "Do not multiply these per-atom changes by the defect atom count and call that a near/far error bar; cancellation and local electronic changes are unmeasured."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("summary_csv", type=pathlib.Path)
    parser.add_argument("output", type=pathlib.Path)
    arguments = parser.parse_args()
    with arguments.summary_csv.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    result = analyze(rows)
    write_json(arguments.output, result)
    for contrast in result["contrasts"]:
        print(contrast["element"], contrast["contrast"], round(contrast["delta_F_mev_per_atom"], 4), "meV/atom", round(contrast["delta_pressure_gpa"], 3), "GPa")


if __name__ == "__main__":
    main()
