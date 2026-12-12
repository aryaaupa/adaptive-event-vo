"""Availability, failure and common-support analysis of saved experiment traces."""

from collections import Counter
import csv
import json
from pathlib import Path
import re

import numpy as np

from adaptive_event_vo.provenance import environment, sha256_file
from .baseline import write_csv


def sample_positions(times, positions, queries, max_gap_s=.1):
    """Linear position association with explicit support, without refitting poses."""
    times, positions, queries = map(lambda x: np.asarray(x, dtype=float), (times, positions, queries))
    if times.ndim != 1 or positions.shape != (len(times), 3) or queries.ndim != 1:
        raise ValueError("position association requires N times, N by 3 positions and a query vector")
    if not np.all(np.isfinite(times)) or not np.all(np.isfinite(positions)) or not np.all(np.isfinite(queries)) or np.any(np.diff(times) <= 0) or not np.isfinite(max_gap_s) or max_gap_s <= 0:
        raise ValueError("positions and times must be finite, ordered and use a positive gap bound")
    sampled, valid = np.zeros((len(queries), 3)), np.zeros(len(queries), bool)
    if not len(times):
        return sampled, valid
    right = np.searchsorted(times, queries, side="left")
    inside = (queries >= times[0]) & (queries <= times[-1])
    exact = inside & (times[np.minimum(right, len(times) - 1)] == queries)
    sampled[exact], valid[exact] = positions[right[exact]], True
    for i in np.flatnonzero(inside & ~exact):
        lo, hi = right[i] - 1, right[i]
        dt = times[hi] - times[lo]
        if dt <= max_gap_s:
            fraction = (queries[i] - times[lo]) / dt
            sampled[i] = positions[lo] * (1 - fraction) + positions[hi] * fraction
            valid[i] = True
    return sampled, valid


def common_support(trajectories: dict, reference: dict, *, end_s: float, grid_s=.02, max_gap_s=.1,
                   min_support_s=.5, coverage_gate=.7):
    """Compare the same queries using each method's original primary Sim(3)."""
    if not trajectories or not np.isfinite(end_s) or end_s <= 0 or grid_s <= 0 or min_support_s < 0 or not 0 < coverage_gate <= 1:
        raise ValueError("invalid common-support definition")
    grid = np.arange(0, end_s, grid_s)
    truth, supported = sample_positions(reference["times"], reference["xyz"], grid, .05)
    estimates = {}
    for name, detail in trajectories.items():
        xyz, mask = sample_positions(detail.get("times", []), np.asarray(detail.get("estimated_xyz", [])).reshape(-1, 3), grid, max_gap_s)
        estimates[name] = xyz
        supported &= mask
    time_support = float(np.sum(np.diff(grid)[supported[:-1] & supported[1:]]))
    enough = time_support >= min_support_s
    errors = {name: float(np.sqrt(np.mean(np.sum((xyz[supported] - truth[supported]) ** 2, axis=1)))) if enough and supported.any() else None for name, xyz in estimates.items()}
    return {"grid_s": grid_s, "candidate_queries": len(grid), "matched_queries": int(supported.sum()),
            "supported_time_s": time_support, "supported_time_fraction": time_support / end_s,
            "minimum_support_s": min_support_s, "eligible_for_whole_clip_comparison": bool(enough and time_support / end_s >= coverage_gate),
            "status": "supported" if enough else "insufficient_common_support", "ate_on_common_queries_m": errors,
            "alignment": "reuse each original primary-segment Sim(3); no new fit on the common subset"}


def trace_diagnostics(rows: list[dict], summary: dict, events=None):
    """Validate time/event accounting and measure availability without pose fill."""
    endpoint = summary["dataset"]["normalized_interval_end_s"]
    counts, durations, violations = Counter(), Counter(), []
    processed, available, longest_gap, gap, previous_end, begin = 0, 0., 0., 0., 0., 0
    losses, losses_with_flow, rates_at_loss = 0, 0, []
    for i, row in enumerate(rows):
        start, end = float(row["start_s"]), float(row["end_s"])
        count = int(row["event_count"])
        if not np.isfinite(start) or not np.isfinite(end) or end <= start or abs(start - previous_end) > 1e-10 or end > endpoint + 1e-10:
            violations.append(f"window {i}: invalid or noncontiguous time interval")
        if count < 0:
            violations.append(f"window {i}: negative event count")
        feedback = row.get("decision_observed_until_s")
        if feedback not in (None, "") and abs(float(feedback) - end) > 1e-10:
            violations.append(f"window {i}: feedback does not end at this window")
        valid = row["pose_valid"]
        if valid not in (True, False, "True", "False"):
            raise ValueError("pose_valid must be a boolean")
        valid = valid is True or valid == "True"
        dt = end - start
        available += dt if valid else 0.
        gap = 0. if valid else gap + dt
        longest_gap = max(longest_gap, gap)
        status = row["vo_status"]
        counts[status] += 1; durations[status] += dt
        if status == "tracking_lost":
            losses += 1; losses_with_flow += row["flow_status"] == "ok"
            if dt > 0:
                rates_at_loss.append(count / dt)
        closed = row["right_closed"]
        if closed not in (True, False, "True", "False"):
            raise ValueError("right_closed must be a boolean")
        closed = closed is True or closed == "True"
        if closed and abs(end - endpoint) < 1e-12:
            violations.append(f"window {i}: explicit clip endpoint must be exclusive")
        if events is not None:
            stop = int(np.searchsorted(events.t, end, side="right" if closed else "left"))
            if stop - begin != count:
                violations.append(f"window {i}: event-index ownership differs from the trace")
            begin = stop
        processed += count; previous_end = end
    if abs(previous_end - endpoint) > 1e-10:
        violations.append("trace does not cover the declared clip endpoint")
    if processed != summary["processed_events_per_repetition"] or len(rows) != summary["representations"]:
        violations.append("trace totals differ from the summary")
    if events is not None and processed != int(np.searchsorted(events.t, endpoint, side="left")):
        violations.append("trace does not consume the selected input exactly once")
    prediction_errors = [float(rows[i - 1]["predicted_next_processing_ms"]) - float(rows[i]["processing_ms"]) for i in range(1, len(rows)) if rows[i - 1].get("predicted_next_processing_ms") not in (None, "")]
    target = summary.get("protocol", {}).get("budget", {}).get("target_compute_fraction")
    measured = [float(row["measured_compute_fraction"]) for row in rows if row.get("measured_compute_fraction") not in (None, "")]
    return {"valid_accounting": not violations, "violations": violations, "event_ownership_checked_against_input": events is not None,
            "processed_events": processed, "windows": len(rows), "online_pose_availability_fraction": available / endpoint,
            "longest_no_pose_interval_s": longest_gap, "tracking_losses": losses,
            "losses_despite_valid_image_flow": losses_with_flow,
            "median_event_rate_at_loss": float(np.median(rates_at_loss)) if rates_at_loss else None,
            "state_window_counts": dict(counts), "state_duration_s": dict(durations),
            "forecast_processing_mae_ms": float(np.mean(np.abs(prediction_errors))) if prediction_errors else None,
            "forecast_underprediction_fraction": float(np.mean(np.asarray(prediction_errors) < 0)) if prediction_errors else None,
            "measured_compute_budget_overrun_fraction": float(np.mean(np.asarray(measured) > target)) if measured and target is not None else None}


def audit_benchmark(directory, output_dir, *, data_dir=None, methods=None):
    directory, output = Path(directory), Path(output_dir)
    report = json.loads((directory / "benchmark.json").read_text())
    methods = methods or [name for name in ("fixed_10ms", "fixed_25ms", "fixed_50ms", "fixed_count", "adaptive", "budgeted") if name in report["protocol"]["methods"]]
    if not methods or set(methods) - set(report["protocol"]["methods"]):
        raise ValueError("audit methods must be present in the source report")
    runs, common, inputs = [], [], {}
    for clip_id in dict.fromkeys(r["clip_id"] for r in report["runs"]):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", clip_id):
            raise ValueError("invalid clip path")
        subset = [r for r in report["runs"] if r["clip_id"] == clip_id]
        events = None
        if data_dir is not None:
            from .benchmark import load_clip
            events, _, source, _ = load_clip(Path(data_dir) / clip_id)
            if source != subset[0]["dataset"]:
                raise ValueError("audit data manifest differs from the run manifest")
        details = {}
        for run in subset:
            if run["dataset"] != subset[0]["dataset"]:
                raise ValueError("methods used different source manifests")
            path = directory / clip_id / run["method"]
            with (path / "windows.csv").open() as handle:
                rows = list(csv.DictReader(handle))
            diagnostic = trace_diagnostics(rows, run, events)
            diagnostic.update({"clip_id": clip_id, "method": run["method"], "primary_time_coverage": run["evaluation"]["primary_time_coverage"],
                               "source_windows_sha256": sha256_file(path / "windows.csv")})
            runs.append(diagnostic)
            if run["method"] in methods:
                details[run["method"]] = json.loads((path / "primary_trajectory.json").read_text())
        reference = json.loads((directory / clip_id / subset[0]["method"] / "reference_trajectory.json").read_text())
        comparison = common_support(details, reference, end_s=subset[0]["dataset"]["normalized_interval_end_s"],
                                    coverage_gate=report["protocol"]["minimum_primary_time_coverage_for_tradeoff"])
        comparison["clip_id"], comparison["methods"] = clip_id, methods
        comparison["eligible_for_whole_clip_comparison"] &= all(r["evaluation"]["primary_time_coverage"] >= report["protocol"]["minimum_primary_time_coverage_for_tradeoff"] for r in subset if r["method"] in methods)
        common.append(comparison); inputs[clip_id] = subset[0]["dataset"]["events_sha256"]
    result = {"schema_version": 1, "source_report_sha256": sha256_file(directory / "benchmark.json"),
              "source_protocol_sha256": report["protocol_sha256"], "analysis_environment": environment(),
              "source_implementation_sha256": sorted({r["environment"]["implementation_sha256"] for r in report["runs"]}),
              "valid_accounting": all(r["valid_accounting"] for r in runs), "input_event_hashes": inputs,
              "availability_scope": "window-duration-weighted availability at each window end; delayed bootstrap anchors do not fill earlier output gaps",
              "runs": runs, "common_support": common}
    output.mkdir(parents=True, exist_ok=True)
    (output / "audit.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    fields = ["clip_id", "method", "online_pose_availability_fraction", "primary_time_coverage", "longest_no_pose_interval_s", "tracking_losses", "losses_despite_valid_image_flow", "processed_events", "windows", "valid_accounting"]
    write_csv(output / "failures.csv", [{k: r[k] for k in fields} for r in runs], fields)
    return result
