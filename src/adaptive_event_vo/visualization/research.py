"""Research figures that retain low coverage, failures and timing variability."""

import csv
import json
from pathlib import Path

import numpy as np

LABELS = {"fixed_10ms": "10 ms", "fixed_25ms": "25 ms", "fixed_50ms": "50 ms", "fixed_count": "count",
          "density_only": "density", "motion_only": "motion", "adaptive": "adaptive", "budgeted_cadence": "cadence cap", "budgeted": "cost budget"}


def plot_research(directory: str | Path, report: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    directory = Path(directory)
    clips = list(dict.fromkeys(r["clip_id"] for r in report["runs"]))
    threshold = report["protocol"]["minimum_primary_time_coverage_for_tradeoff"]
    colors = plt.get_cmap("tab10").colors
    fig, axes = plt.subplots(1, len(clips), figsize=(6.5 * len(clips), 5), squeeze=False, layout="constrained")
    for axis, clip in zip(axes[0], clips):
        selected = [r for r in report["runs"] if r["clip_id"] == clip]
        for j, run in enumerate(selected):
            e = run["evaluation"]
            error = e.get("ate_rmse_m")
            if error is None:
                continue
            x = run["total_processing_ms_median"]
            coverage = e["primary_time_coverage"]
            axis.errorbar(x, error, xerr=[[x - run["total_processing_ms_min"]], [run["total_processing_ms_max"] - x]], color=colors[j % len(colors)], capsize=3, alpha=.7)
            axis.scatter(x, error, color=colors[j % len(colors)], marker="o" if coverage >= threshold else "x", s=65)
            axis.annotate(f"{LABELS[run['method']]} ({coverage:.0%})", (x, error), xytext=(5, 4 + 9 * (j % 2)), textcoords="offset points", fontsize=8)
        if not any(r["evaluation"].get("ate_rmse_m") is not None for r in selected):
            axis.text(.5, .5, "No observable trajectory alignment\nAll failures retained in the table", transform=axis.transAxes, ha="center")
        axis.set(title=clip, xlabel="Total processing time · median and range (ms)", ylabel="Primary-segment Sim(3) ATE RMSE (m)")
        axis.grid(alpha=.2)
    fig.suptitle(f"Accuracy versus computation · labels show primary time coverage\n× indicates coverage < {threshold:.0%}; fragment errors do not establish whole-clip accuracy", fontweight="bold")
    _save(fig, directory / "accuracy_compute.png", plt)

    fig, axes = plt.subplots(1, len(clips), figsize=(6.5 * len(clips), 5), squeeze=False, layout="constrained")
    for axis, clip in zip(axes[0], clips):
        selected = [r for r in report["runs"] if r["clip_id"] == clip]
        reference_path = directory / clip / selected[0]["method"] / "reference_trajectory.json"
        reference = json.loads(reference_path.read_text())
        if len(reference["xyz"]):
            xyz = np.asarray(reference["xyz"])
            axis.plot(xyz[:, 0], xyz[:, 1], color="black", linewidth=2.2, label="Ground truth · whole clip")
        for j, run in enumerate(selected):
            detail = json.loads((directory / clip / run["method"] / "primary_trajectory.json").read_text())
            if detail.get("estimated_xyz"):
                xyz = np.asarray(detail["estimated_xyz"])
                axis.plot(xyz[:, 0], xyz[:, 1], color=colors[j % len(colors)], linewidth=1,
                          label=f"{LABELS[run['method']]} · {run['evaluation']['primary_time_coverage']:.0%}")
        axis.set(title=clip, xlabel="World x (m)", ylabel="World y (m)", aspect="equal")
        axis.grid(alpha=.2); axis.legend(frameon=False, fontsize=8)
    fig.suptitle("Estimated versus ground-truth trajectory · world x–y projection\nOne Sim(3) per primary segment; lost segments are not stitched", fontweight="bold")
    _save(fig, directory / "trajectories.png", plt)

    fig, axes = plt.subplots(len(clips), 2, figsize=(12, 4 * len(clips)), squeeze=False, layout="constrained")
    for i, clip in enumerate(clips):
        selected = [r for r in report["runs"] if r["clip_id"] == clip]
        for j, run in enumerate(selected):
            with (directory / clip / run["method"] / "windows.csv").open() as handle:
                rows = list(csv.DictReader(handle))
            axes[i, 0].plot([float(r["reference_s"]) for r in rows], [float(r["duration_s"]) * 1000 for r in rows],
                            label=LABELS[run["method"]], linewidth=1, color=colors[j % len(colors)])
        axes[i, 0].set(title=clip, xlabel="Recording-relative reference time (s)", ylabel="Window duration (ms)")
        axes[i, 0].grid(alpha=.2); axes[i, 0].legend(ncols=3, fontsize=8, frameon=False)
        axes[i, 1].bar(np.arange(len(selected)), [r["representations"] for r in selected], color=[colors[j % len(colors)] for j in range(len(selected))])
        axes[i, 1].set(xticks=np.arange(len(selected)), xticklabels=[LABELS[r["method"]] for r in selected],
                       title=f"Equal input workload · {selected[0]['processed_events_per_repetition']:,} events / policy", ylabel="Representations")
    fig.suptitle("Window policies and actual representation workload · no event dropping", fontweight="bold")
    _save(fig, directory / "window_policies.png", plt)


def _save(fig, path, plt):
    try:
        fig.savefig(path, dpi=150)
    finally:
        plt.close(fig)
