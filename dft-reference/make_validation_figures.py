import json
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from qe_reference import digest, write_json


ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/20261204_dft_sop"
SPECS = [("ag_pair_c60_k3.json", "60/480 Ry\nk3 / sigma .02"),
         ("ag_pair_c80_k3.json", "80/640 Ry\nk3 / sigma .02"),
         ("ag_pair_c60_k4.json", "60/480 Ry\nk4 / sigma .02"),
         ("ag_pair_c60_k3_sigma01.json", "60/480 Ry\nk3 / sigma .01")]


def read(name):
    return json.loads((EXPERIMENT / name).read_text(encoding="utf-8"))


def save(figure, name):
    destination = EXPERIMENT / "figures"
    figure.savefig(destination / (name + ".png"), dpi=170)
    figure.savefig(destination / (name + ".svg"))
    plt.close(figure)


def pair_figure():
    pairs = [(read(filename) if (EXPERIMENT / filename).exists() else None, label) for filename, label in SPECS]
    figure, axes = plt.subplots(2, 2, figsize=(13, 9.5), layout="constrained")
    baseline = pairs[0][0]
    mlip = baseline["comparison"]["mlip_delta_ev"] * 1000
    for index, (pair, label) in enumerate(pairs):
        if pair is None:
            axes[0, 0].text(index, 5, "NOT AVAILABLE", rotation=90, ha="center", color="#8a6371", fontsize=8)
            continue
        contrast = pair["comparison"]["reference_delta_ev"] * 1000
        axes[0, 0].bar(index, contrast, color="#197f91", width=.55)
        axes[0, 0].text(index, contrast + 1, "%.3f" % contrast, ha="center", fontsize=9)
    axes[0, 0].axhline(mlip, color="#bc6c25", linestyle="--", label="MLIP %.3f meV" % mlip)
    axes[0, 0].set(title="A. Same 31-atom geometry pair", ylabel="F(far) - F(near), meV", xticks=range(4), xticklabels=[label for pair, label in pairs], xlim=(-.6, 3.6))
    axes[0, 0].tick_params(axis="x", labelsize=8)
    axes[0, 0].legend(fontsize=9)
    axes[0, 0].margins(y=.18)
    axes[0, 1].axhspan(-2, 2, color="#bcd8cd", alpha=.5, label="Frozen +/-2 meV local-sensitivity gate")
    changes = []
    for index, (pair, label) in enumerate(pairs[1:]):
        if pair is None:
            axes[0, 1].text(index, 0, "N/A", ha="center", va="center", color="#8a6371")
            continue
        difference = (pair["comparison"]["reference_delta_ev"] - baseline["comparison"]["reference_delta_ev"]) * 1000
        changes.append(difference)
        axes[0, 1].bar(index, difference, color="#2b8b68" if abs(difference) <= 2 else "#bd4d45", width=.5)
        axes[0, 1].annotate("%+.3f" % difference, (index, difference), xytext=(0, 5 if difference >= 0 else -7), textcoords="offset points", ha="center", va="bottom" if difference >= 0 else "top")
    margin = max([4] + [abs(value) * 1.4 for value in changes])
    axes[0, 1].set(title="B. One-factor changes from baseline", ylabel="Change in paired contrast, meV", xticks=range(3), xticklabels=["Joint cutoff", "k3 to k4", "sigma .02 to .01"], ylim=(-margin, margin), xlim=(-.6, 2.6))
    axes[0, 1].legend(fontsize=8, loc="upper left")
    for member, color in (("near", "#197f91"), ("far", "#b16b28")):
        task = baseline[member]
        positions = np.asarray(task["geometry"]["positions_angstrom"])
        lengths = np.diag(task["geometry"]["signature"]["cell_angstrom"])
        positions -= np.rint(positions / lengths) * lengths
        distances = np.linalg.norm(positions, axis=1)
        norms = np.linalg.norm(task["parsed"]["forces_ev_per_angstrom"], axis=1)
        axes[1, 0].scatter(distances, norms, s=40, alpha=.7, color=color, label=member + " DFT")
        transfer = read("force_transfer_" + member + ".json")
        axes[1, 1].bar([0 if member == "near" else 1], [transfer["component_rmse_ev_per_angstrom"]], width=.45, color=color)
        axes[1, 1].text(0 if member == "near" else 1, transfer["component_rmse_ev_per_angstrom"] + .0007, "%.5f" % transfer["component_rmse_ev_per_angstrom"], ha="center")
    axes[1, 0].axhline(.05, color="#bd4d45", linestyle=":", label="Geometry-transfer warning: 0.05")
    axes[1, 0].set(title="C. DFT residual forces at MLIP minima", xlabel="Distance to removed ideal site, angstrom", ylabel="Atomic force norm, eV/angstrom", ylim=(0, .075))
    axes[1, 0].legend(fontsize=8)
    axes[1, 1].set(title="D. Species/coordinate-aligned force comparison", ylabel="Component RMSE, eV/angstrom", xticks=[0, 1], xticklabels=["near, 31 atoms", "far, 31 atoms"], ylim=(0, .03))
    axes[1, 1].text(.5, .029, "Same two selected structures only\nNot a population-wide accuracy estimate", ha="center", va="top", fontsize=9, color="#465a6e")
    for axis in axes.ravel():
        axis.grid(axis="y", alpha=.16)
    figure.suptitle("Independent reference contrasts: agreement, numerical sensitivity and remaining forces", fontsize=15, fontweight="bold")
    figure.supxlabel("Fixed MLIP coordinates; QE PBE-D3(0), two-body; no DFT relaxation; shaded threshold is not an uncertainty interval", fontsize=10)
    save(figure, "pair_validation")


def eos_figure():
    figure, axes = plt.subplots(1, 2, figsize=(12, 5.3), layout="constrained")
    for axis, symbol, color in zip(axes, ("Ag", "Au"), ("#197f91", "#b16b28")):
        data = read(symbol.lower() + "_local_eos.json")
        points = data["points"]
        volumes = np.array([point["volume_angstrom3_per_atom"] for point in points])
        energies = np.array([point["energy_ev_per_atom"] for point in points])
        center_volume, center_energy = volumes[2], energies[2]
        axis.plot((volumes / center_volume - 1) * 100, (energies - center_energy) * 1000, "o", color=color, label="DFT samples")
        for key, linestyle, span in (("fit_five_points", "-", (volumes[0], volumes[-1])), ("fit_central_three", "--", (volumes[1], volumes[-2]))):
            fit = data[key]
            grid = np.linspace(*span, 200)
            fitted = np.polyval(fit["polynomial_coefficients"], grid - fit["volume_origin_angstrom3"]) + fit["energy_origin_ev"]
            axis.plot((grid / center_volume - 1) * 100, (fitted - center_energy) * 1000, linestyle, color=color, alpha=.8, label="5-point local fit" if key == "fit_five_points" else "3-point local fit")
        broad, narrow = data["fit_five_points"], data["fit_central_three"]
        axis.axvline(0, color="#7c8995", linewidth=.8, label="MLIP equilibrium volume")
        axis.set(title=symbol + " primitive cell", xlabel="Volume change from MLIP reference, %", ylabel="F(V) - F(V reference), meV/atom")
        axis.text(.5, .96, "a(5pt) = %.6f A\na(3pt) = %.6f A\nB(5pt) = %.2f GPa\n3-point slope - stress pressure = %+.3f GPa" % (broad["fcc_lattice_angstrom"], narrow["fcc_lattice_angstrom"], broad["local_bulk_modulus_gpa"], data["three_point_slope_minus_analytic_pressure_gpa"]), transform=axis.transAxes, va="top", ha="center", fontsize=9, bbox={"facecolor": "white", "alpha": .8, "edgecolor": "none"})
        axis.grid(alpha=.15)
        axis.legend(fontsize=8, loc="upper center", bbox_to_anchor=(.5, .70))
    figure.suptitle("Low-cost endpoint EOS diagnostics, not a converged equation-of-state benchmark", fontsize=14, fontweight="bold")
    figure.supxlabel("80/640 Ry, 16^3 mesh, MV 0.02 Ry. Fit-window spread is not a confidence interval; no zero-width extrapolation.", fontsize=10)
    save(figure, "endpoint_eos")


def resource_figure():
    data = read("completed_summary.json")
    records = data["resource_accounting"]
    names = [record["run"] for record in records]
    reserved = [record["reserved_core_hours"] for record in records]
    measured = [(record["scheduler"] or {}).get("allocated_cpu_seconds", 0) / 3600 for record in records]
    positions = np.arange(len(names))
    figure, axis = plt.subplots(figsize=(12, 4.6), layout="constrained")
    axis.bar(positions - .18, reserved, width=.35, color="#a5bcc8", label="Conservative reserved CPU-hours")
    axis.bar(positions + .18, measured, width=.35, color="#197f91", label="Allocated CPUs x observed scheduler elapsed")
    axis.set(xticks=positions, xticklabels=names, ylabel="Logical CPU-hours", title="Resource accounting: reservations are not measured usage")
    axis.legend(fontsize=9)
    axis.grid(axis="y", alpha=.15)
    figure.supxlabel("8 MPI ranks allocated 16 logical CPUs with no-SMT here. Pending time is excluded; allocated CPU-time is not CPU utilization.", fontsize=10)
    save(figure, "resource_accounting")


def energy_figure():
    data = read("ag_baseline_energy_components.json")["differences_mev"]
    findings = read("session_findings.json")
    figure, axes = plt.subplots(1, 2, figsize=(12.8, 5.5), layout="constrained")
    values = [data["total_f"], data["internal_e"], data["pbe_component_f"]]
    bars = axes[0].bar(range(3), values, color=["#197f91", "#7f9baf", "#ad875d"], width=.6)
    for bar, value in zip(bars, values):
        axes[0].text(bar.get_x() + bar.get_width()/2, value + .7, "%.3f" % value, ha="center")
    axes[0].set(xticks=range(3), xticklabels=["Printed total F", "Printed internal E", "F minus D3\n(algebra only)"],
                ylabel="Far - near contrast, meV", ylim=(0, 64), title="A. Different energy definitions at the same geometry")
    axes[0].text(.03, .96, "Direct D3 contrast: +%.3f meV\nSmearing contrast: %+.3f meV" % (data["d3"], data["smearing_minus_ts"]), transform=axes[0].transAxes, va="top", fontsize=9)
    selected = [entry for entry in findings["refinements"] if entry["kind"] != "cutoff"]
    values = [entry["near_only_total_energy_change_mev"] for entry in selected]
    bars = axes[1].bar(range(2), values, color="#8c9eaa", width=.5)
    for bar, value in zip(bars, values):
        axes[1].text(bar.get_x() + bar.get_width()/2, value + (3 if value > 0 else -3), "%+.3f" % value, ha="center", va="bottom" if value > 0 else "top")
    axes[1].axhline(0, color="#566a79", linewidth=.8)
    axes[1].set(xticks=range(2), xticklabels=["k3 to k4", "sigma .02 to .01"], ylabel="Near-only F change, meV",
                title="B. One-sided shifts cannot replace a paired test", ylim=(-145, 65))
    axes[1].text(.5, .96, "Far-side jobs never started.\nPaired changes are UNKNOWN, not these bars.", transform=axes[1].transAxes, ha="center", va="top", fontsize=10,
                 bbox={"facecolor": "white", "edgecolor": "none", "alpha": .9})
    for axis in axes:
        axis.grid(axis="y", alpha=.15)
    figure.suptitle("What existing outputs explain, and what they cannot establish", fontsize=15, fontweight="bold")
    figure.supxlabel("No new DFT or MLIP evaluations for this figure. D3 subtraction does not change geometry or identify the MLIP checkpoint.", fontsize=10)
    save(figure, "energy_definition_and_missing_pair")


def main():
    (EXPERIMENT / "figures").mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.titleweight": "bold", "figure.facecolor": "#f7f9fb"})
    pair_figure()
    eos_figure()
    resource_figure()
    energy_figure()
    filenames = [name for name, label in SPECS if (EXPERIMENT / name).exists()]
    filenames += ["ag_local_eos.json", "au_local_eos.json", "force_transfer_near.json", "force_transfer_far.json", "completed_summary.json"]
    filenames += ["ag_baseline_energy_components.json", "session_findings.json"]
    write_json(EXPERIMENT / "figures/validation_provenance.json", {
        "script_sha256": digest(__file__), "data_sha256": {name: digest(EXPERIMENT / name) for name in filenames},
        "scope": "Figures generated only from archived numeric evidence; unavailable cases are not plotted as zero; no invented uncertainty bars"})
    print(EXPERIMENT / "figures")


if __name__ == "__main__":
    main()
