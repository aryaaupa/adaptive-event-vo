"""Compact availability and work-budget plots for the follow-up experiment."""

import csv
import json
from pathlib import Path

import numpy as np

from .research import LABELS


def plot_availability(directory, output_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    directory = Path(directory)
    report = json.loads((directory / "benchmark.json").read_text())
    clips = list(dict.fromkeys(r["clip_id"] for r in report["runs"]))
    fig, axes = plt.subplots(1, len(clips), figsize=(12, 4.8), squeeze=False, layout="constrained")
    for axis, clip in zip(axes[0], clips):
        runs = [r for r in report["runs"] if r["clip_id"] == clip]
        for lane, run in enumerate(runs):
            with (directory / clip / run["method"] / "windows.csv").open() as handle:
                rows = list(csv.DictReader(handle))
            for available, color in ((False, "#e1e5e8"), (True, "#286c72")):
                spans = [(float(r["start_s"]), float(r["end_s"]) - float(r["start_s"])) for r in rows if (r["pose_valid"] == "True") == available]
                axis.broken_barh(spans, (lane - .32, .64), facecolors=color)
        axis.set(yticks=np.arange(len(runs)), yticklabels=[LABELS[r["method"]] for r in runs], xlabel="Time from first selected event (s)",
                 title=runs[0]["dataset"]["sequence"], ylim=(-.7, len(runs) - .3))
        axis.invert_yaxis(); axis.grid(axis="x", alpha=.15)
    fig.legend(handles=[Patch(color="#286c72", label="Pose available at window end"), Patch(color="#e1e5e8", label="Waiting / tracking lost")],
               loc="outside lower center", ncols=2, frameon=False)
    fig.suptitle("Pose output availability over the whole clip\nDelayed bootstrap anchors do not fill earlier gaps", fontsize=13)
    try: fig.savefig(output_path, dpi=150)
    finally: plt.close(fig)


def plot_budget_comparison(report, audit, output_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    clips = list(dict.fromkeys(r["clip_id"] for r in report["runs"]))
    fig, axes = plt.subplots(2, len(clips), figsize=(12, 7), squeeze=False, layout="constrained")
    for column, clip in enumerate(clips):
        runs = [r for r in report["runs"] if r["clip_id"] == clip]
        x = np.arange(len(runs))
        colors = ["#286c72" if r["method"] == "budgeted" else "#8ea4b0" for r in runs]
        duty = [r["total_processing_ms_median"] / (1000 * r["dataset"]["normalized_interval_end_s"]) for r in runs]
        axes[0, column].bar(x, duty, color=colors)
        target = report["protocol"]["budget"]["target_compute_fraction"]
        axes[0, column].axhline(target, color="#b66b42", linestyle="--", linewidth=1, label="Model target")
        axes[0, column].set(title=runs[0]["dataset"]["sequence"], ylabel="Measured compute / recording time", xticks=x, xticklabels=[LABELS[r["method"]] for r in runs])
        axes[0, column].tick_params(axis="x", labelrotation=35); axes[0, column].legend(frameon=False, fontsize=8)
        availability = [next(r["online_pose_availability_fraction"] for r in audit["runs"] if r["clip_id"] == clip and r["method"] == run["method"]) for run in runs]
        axes[1, column].bar(x - .18, availability, width=.36, color="#286c72", label="Output available")
        axes[1, column].bar(x + .18, [r["evaluation"]["primary_time_coverage"] for r in runs], width=.36, color="#8ea4b0", label="Primary segment support")
        axes[1, column].set(ylim=(0, 1.05), ylabel="Fraction of the full clip", xticks=x, xticklabels=[LABELS[r["method"]] for r in runs])
        axes[1, column].tick_params(axis="x", labelrotation=35); axes[1, column].legend(frameon=False, fontsize=8)
    fig.suptitle("Processing cost and tracking support on new temporal holdouts\nLower compute is not an accuracy improvement when support changes", fontsize=13)
    try: fig.savefig(output_path, dpi=150)
    finally: plt.close(fig)
