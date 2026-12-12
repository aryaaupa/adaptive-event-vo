"""Fit an explicit nonnegative cost model using development timing traces only."""

import csv
from dataclasses import asdict
import json
from pathlib import Path

import numpy as np
from scipy.optimize import nnls

from adaptive_event_vo.adaptive.budget_controller import CostModel
from adaptive_event_vo.provenance import environment, sha256_file


def fit_cost_model(development_dir, output_path):
    directory, output = Path(development_dir), Path(output_path)
    report = json.loads((directory / "benchmark.json").read_text())
    if report["split"] != "development":
        raise ValueError("cost fitting accepts development results only")
    permitted = {clip["id"] for clip in report["protocol"]["development"]}
    train_x, train_y, validation_x, validation_y, sources = [], [], [], [], []
    for run in report["runs"]:
        if run["clip_id"] not in permitted:
            raise ValueError("cost trace is outside the declared development split")
        path = directory / run["clip_id"] / run["method"] / "windows.csv"
        with path.open() as handle:
            rows = list(csv.DictReader(handle))
        boundary = max(2, int(len(rows) * .6))
        for i in range(1, len(rows)):
            row, previous = rows[i], rows[i - 1]
            x = [1., int(row["event_count"]) / 1000, int(previous["accepted_tracks"]) / 100, int(previous["map_points"]) / 100]
            y = float(row["processing_ms"])
            if not np.all(np.isfinite(x)) or not np.isfinite(y) or min(x) < 0 or y < 0:
                raise ValueError("invalid development timing observation")
            if i < boundary:
                train_x.append(x); train_y.append(y)
            else:
                validation_x.append(x); validation_y.append(y)
        sources.append({"clip_id": run["clip_id"], "method": run["method"], "windows_sha256": sha256_file(path)})
    if len(train_x) < 8 or len(validation_x) < 4:
        raise ValueError("not enough development data for chronological calibration")
    x, y = np.asarray(train_x), np.asarray(train_y)
    coefficients, _ = nnls(x, y)
    prediction = x @ coefficients
    safety = max(1., float(np.percentile(y / np.maximum(prediction, 1e-6), 95)))
    model = CostModel(*map(float, coefficients), safety)
    vx, vy = np.asarray(validation_x), np.asarray(validation_y)
    residual = vx @ coefficients * safety - vy
    fitted = {"schema_version": 1, "model": asdict(model), "fitting_method": "nonnegative least squares; 95th percentile training cost ratio as safety factor",
              "features": ["intercept", "current window events / 1000", "previous accepted image tracks / 100", "previous map landmarks / 100"],
              "validation_split": "first 60% of each development trace for fitting; remaining 40% for timing validation",
              "training_rows": len(x), "validation_rows": len(vx), "training_matrix_rank": int(np.linalg.matrix_rank(x)),
              "validation_mae_ms": float(np.mean(np.abs(residual))), "validation_rmse_ms": float(np.sqrt(np.mean(residual**2))),
              "validation_underprediction_fraction": float(np.mean(residual < 0)), "uses_ground_truth": False, "uses_test_traces": False,
              "source_report_sha256": sha256_file(directory / "benchmark.json"), "source_protocol_sha256": report["protocol_sha256"],
              "source_environment": report["runs"][0]["environment"], "analysis_environment": environment(), "sources": sources}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(fitted, indent=2, allow_nan=False) + "\n")
    return fitted
