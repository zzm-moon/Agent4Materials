import csv
import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from qe_reference import digest, write_json


ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/20261204_dft_sop"
COLORS = {"Ag": "#127b8e", "Au": "#bd6e16"}


def main():
    with (EXPERIMENT / "scf_summary.csv").open(encoding="utf-8", newline="") as stream:
        rows = {row["task"]: row for row in csv.DictReader(stream)}
    small = json.loads((EXPERIMENT / "small_cell_candidates/manifest.json").read_text(encoding="utf-8"))
    original_path = ROOT / "experiments/20261203/reference_candidates/candidate_manifest.json"
    original = json.loads(original_path.read_text(encoding="utf-8"))
    original_energies = {entry["file"]: entry["mlip_predicted_energy_ev"] for entry in original["candidates"]}
    figures = EXPERIMENT / "figures"
    figures.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.titleweight": "bold", "figure.facecolor": "#f7f9fb"})
    figure, panels = plt.subplots(2, 2, figsize=(12.5, 9), layout="constrained")
    for symbol in ("Ag", "Au"):
        keys = [symbol + "_primitive_pbe_d3zero_2body", symbol + "_cut60_k12_sigma02", symbol + "_cut60_k16_sigma02"]
        energies = np.array([float(rows[key]["energy_ev"]) for key in keys])
        panels[0, 0].plot([8, 12, 16], (energies - energies[-1]) * 1000, "o-", color=COLORS[symbol], label=symbol)
        panels[1, 0].plot([12, 16], [float(rows[symbol + "_cut60_k" + str(mesh) + "_sigma02"]["pressure_kbar"]) / 10 for mesh in (12, 16)], "o-", color=COLORS[symbol], label=symbol + " 60/480 Ry")
        panels[1, 0].plot([12, 16], [float(rows[symbol + "_cut80_k" + str(mesh) + "_sigma02"]["pressure_kbar"]) / 10 for mesh in (12, 16)], "s--", color=COLORS[symbol], label=symbol + " 80/640 Ry")
    panels[0, 0].set(title="A. Primitive-cell k-grid sensitivity (DFT)", xlabel="Mesh size along each primitive reciprocal vector", ylabel="F(k) - F(k=16), meV/atom", xticks=[8, 12, 16])
    panels[0, 0].legend()
    cutoff_changes = [(float(rows[symbol + "_cut80_k16_sigma02"]["energy_ev"]) - float(rows[symbol + "_cut60_k16_sigma02"]["energy_ev"])) * 1000 for symbol in ("Ag", "Au")]
    panels[0, 1].bar(["Ag", "Au"], cutoff_changes, color=[COLORS[symbol] for symbol in ("Ag", "Au")], width=0.5)
    panels[0, 1].axhline(0, color="#637383", linewidth=0.8)
    for index, value in enumerate(cutoff_changes):
        panels[0, 1].text(index, value - 0.45, "%.3f" % value, ha="center", va="top")
    panels[0, 1].set(title="B. Joint basis refinement at k=16 (DFT)", ylabel="F(80/640 Ry) - F(60/480 Ry), meV/atom", ylim=(-13.5, 0.8))
    panels[1, 0].axhline(0, color="#637383", linewidth=0.8)
    panels[1, 0].set(title="C. Pressure at the same fixed primitive geometry", xlabel="Primitive k-grid size", ylabel="Pressure (GPa)", xticks=[12, 16])
    panels[1, 0].legend(fontsize=8)
    for index, symbol in enumerate(("Ag", "Au")):
        small_difference = small["delta_far_minus_near_ev"][symbol] * 1000
        large_difference = (original_energies[symbol + "_host_far.vasp"] - original_energies[symbol + "_host_shell_1.vasp"]) * 1000
        values = [small_difference, large_difference]
        bars = panels[1, 1].bar(np.array([0, 1]) + index * 0.34, values, width=0.3, color=COLORS[symbol], label=symbol + " host")
        for bar, value in zip(bars, values):
            panels[1, 1].text(bar.get_x() + bar.get_width() / 2, value + (2 if value > 0 else -2), "%.2f" % value, ha="center", va="bottom" if value > 0 else "top", fontsize=9)
    panels[1, 1].axhline(0, color="#637383", linewidth=0.8)
    panels[1, 1].set(title="D. Finite-size warning (MLIP only, not DFT)", ylabel="E(far) - E(near), meV", xticks=[0.17, 1.17], xticklabels=["31 atoms", "107 atoms"], ylim=(-80, 42))
    panels[1, 1].legend(fontsize=8)
    figure.suptitle("Numerical sensitivity and why a small-cell probe is not the original target", fontsize=16, fontweight="bold")
    for panel in panels.ravel():
        panel.grid(axis="y", alpha=0.15)
    figure.savefig(figures / "sensitivity_and_scale.png", dpi=160)
    figure.savefig(figures / "sensitivity_and_scale.svg")
    plt.close(figure)
    write_json(figures / "provenance.json", {"script_sha256": digest(__file__), "data_sha256": {
        "scf_summary.csv": digest(EXPERIMENT / "scf_summary.csv"),
        "small_cell_candidates/manifest.json": digest(EXPERIMENT / "small_cell_candidates/manifest.json"),
        "original_candidate_manifest": digest(original_path)},
        "conditions": "A-C: fixed one-atom primitive cells, PBE+D3 zero damping two-body, MV 0.02 Ry, explicit basis/k changes. D: single audited MLIP, fixed host-equilibrium cells, relaxed geometries.",
        "interpretation": "Sensitivity is not a defect error bound; panel D contains no DFT labels."})
    print(figures)


if __name__ == "__main__":
    main()
