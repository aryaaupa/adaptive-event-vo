"""Frozen-protocol comparisons in isolated workers, with failures and coverage."""

from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter

import cv2
import numpy as np

from adaptive_event_vo.adaptive.policies import METHODS, OnlineScheduler
from adaptive_event_vo.adaptive import ControllerConfig
from adaptive_event_vo.adaptive.budget_controller import BudgetConfig
from adaptive_event_vo.datasets import load_events
from adaptive_event_vo.datasets.calibration import CameraCalibration
from adaptive_event_vo.datasets.ground_truth import PoseSeries
from adaptive_event_vo.motion import FlowConfig, estimate_flow, tracking_frame
from adaptive_event_vo.motion.odometry import OdometryConfig, VisualOdometry
from adaptive_event_vo.provenance import environment, sha256_file
from .baseline import write_csv
from .trajectory_metrics import evaluate_trajectory


def load_protocol(path: str | Path) -> dict:
    p = json.loads(Path(path).read_text())
    allowed = {"protocol_version", "description", "seed", "repetitions", "warmup_windows", "methods", "development", "test",
               "controller", "flow", "odometry", "evaluation", "primary_segment_rule", "minimum_primary_time_coverage_for_tradeoff"}
    version = p.get("protocol_version")
    if version == 2:
        allowed |= {"budget"}
    if set(p) != allowed or version not in (1, 2):
        raise ValueError("protocol fields must match version 1 or 2")
    if version == 2:
        budget = BudgetConfig.from_dict(p["budget"])
        for digest in (budget.fit_report_sha256, budget.development_report_sha256):
            if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
                raise ValueError("budget calibration provenance requires SHA-256 hashes")
    if set(p["methods"]) & {"budgeted", "budgeted_cadence"} and version != 2:
        raise ValueError("budgeted policies require a version-2 protocol")
    ControllerConfig(**p["controller"]); FlowConfig(**p["flow"]); OdometryConfig(**p["odometry"])
    if not isinstance(p["repetitions"], int) or not 1 <= p["repetitions"] <= 20 or not isinstance(p["warmup_windows"], int) or not 0 <= p["warmup_windows"] <= 20:
        raise ValueError("invalid repetitions or warm-up")
    if not isinstance(p["seed"], int) or not 0 <= p["seed"] < 2**31:
        raise ValueError("seed must be an integer in [0, 2**31)")
    if not p["methods"] or len(set(p["methods"])) != len(p["methods"]) or set(p["methods"]) - set(METHODS):
        raise ValueError("invalid or repeated policy names")
    eval_fields = {"gt_max_gap_s", "pose_max_gap_s", "rpe_lag_s", "rpe_grid_s"}
    if set(p["evaluation"]) != eval_fields or any(not np.isfinite(v) or v <= 0 for v in p["evaluation"].values()):
        raise ValueError("invalid evaluation settings")
    if not 0 < p["minimum_primary_time_coverage_for_tradeoff"] <= 1:
        raise ValueError("coverage threshold must be in (0,1]")
    ids = []
    for clip in p["development"] + p["test"]:
        if set(clip) != {"id", "sequence", "start_s", "duration_s"} or not re.fullmatch(r"[A-Za-z0-9_-]+", clip["id"]):
            raise ValueError("invalid clip definition")
        if not np.isfinite(clip["start_s"]) or clip["start_s"] < 0 or not np.isfinite(clip["duration_s"]) or clip["duration_s"] <= 0:
            raise ValueError("invalid clip interval")
        ids.append(clip["id"])
    if len(ids) != len(set(ids)) or set(x["sequence"] for x in p["development"]) & set(x["sequence"] for x in p["test"]):
        raise ValueError("development/test sequences and clip IDs must be disjoint")
    if p["primary_segment_rule"] != "longest temporal span; earliest on ties; independent of accuracy":
        raise ValueError("unsupported primary-segment rule")
    return p


def load_clip(directory: str | Path) -> tuple:
    directory = Path(directory).resolve()
    manifest = json.loads((directory / "manifest.json").read_text())
    def member(key):
        path = (directory / manifest[key]).resolve()
        if not path.is_relative_to(directory):
            raise ValueError("manifest member escapes clip directory")
        return path
    source = member("events_file")
    if sha256_file(source) != manifest["events_sha256"]:
        raise ValueError("event hash differs from the clip manifest")
    gt_path = member("groundtruth_file")
    if sha256_file(gt_path) != manifest["groundtruth_sha256"]:
        raise ValueError("ground-truth hash differs from the clip manifest")
    events = load_events(source, width=manifest["width"], height=manifest["height"], timestamp_unit=manifest["timestamp_unit"])
    calibration = CameraCalibration.from_dict(manifest["calibration"])
    if (calibration.width, calibration.height) != (events.width, events.height):
        raise ValueError("calibration dimensions disagree with events")
    return events, calibration, manifest, gt_path


def run_pass(events, calibration, end_s, method, protocol, *, limit=None, collect=True):
    """Estimator never receives ground truth. All policies consume each event once."""
    cv2.setRNGSeed(protocol["seed"])
    scheduler = OnlineScheduler(events, method=method, end_s=end_s, config=ControllerConfig(**protocol["controller"]),
                                budget=BudgetConfig.from_dict(protocol["budget"]) if "budget" in protocol else None)
    flow_config = FlowConfig(**protocol["flow"])
    vo = VisualOdometry(calibration, flow_config, OdometryConfig(**protocol["odometry"]))
    previous, previous_time = None, None
    rows, delay_arrays, output_delay_arrays = [], [], []
    stages = {"scheduling_ms": 0., "representation_ms": 0., "motion_ms": 0., "odometry_ms": 0., "controller_ms": 0.}
    processing, consumed, windows, utilizations = [], 0, 0, []
    signature = hashlib.sha256()
    while limit is None or windows < limit:
        tick = perf_counter()
        window = scheduler.next_window()
        scheduled = perf_counter()
        if window is None:
            break
        frame = tracking_frame(events, window, flow_config)
        represented = perf_counter()
        flow = None if previous is None else estimate_flow(previous, frame, dt_s=window.reference_s - previous_time, config=flow_config)
        speed = float(np.median(np.linalg.norm(flow.displacement_px, axis=1)) / flow.dt_s) if flow is not None and flow.status == "ok" else None
        motion_done = perf_counter()
        state = vo.update(frame, window.reference_s, window.end_s)
        pose_done = perf_counter()
        decision = scheduler.observe(window, speed, accepted_tracks=flow.accepted if flow is not None else 0, map_points=state["map_points"])
        done = perf_counter()
        intervals = dict(zip(stages, [scheduled - tick, represented - scheduled, motion_done - represented, pose_done - motion_done, done - pose_done]))
        for key, value in intervals.items():
            stages[key] += value * 1000
        processing_ms = (done - tick) * 1000
        processing.append(processing_ms)
        utilizations.append(processing_ms / (1000 * (window.end_s - window.start_s)))
        consumed += window.event_count
        windows += 1
        row = {"window_index": window.index, "start_s": window.start_s, "end_s": window.end_s, "reference_s": window.reference_s,
               "duration_s": window.end_s - window.start_s, "right_closed": window.right_closed,
               "event_count": window.event_count, "flow_status": flow.status if flow is not None else "initialization",
               "accepted_tracks": flow.accepted if flow is not None else 0, "image_speed_px_s": speed,
               "vo_status": state["status"], "segment": state["segment"], "map_points": state["map_points"],
               "pose_valid": state["pose_valid"], "next_duration_s": decision["next_duration_s"] if decision else None,
               "decision_observed_until_s": decision["observed_until_s"] if decision else None,
               "motion_fallback": decision["motion_fallback"] if decision else None,
               "predicted_next_processing_ms": decision.get("predicted_next_processing_ms") if decision else None,
               "predicted_compute_fraction": decision.get("predicted_compute_fraction") if decision else None,
               "predicted_budget_feasible": decision.get("predicted_budget_feasible") if decision else None,
               "measured_compute_fraction": utilizations[-1],
               "processing_ms": processing_ms, **{k: v * 1000 for k, v in intervals.items()}}
        signature.update(json.dumps({k: v for k, v in row.items() if not k.endswith("_ms") and k != "measured_compute_fraction"}, sort_keys=True).encode())
        if collect:
            rows.append(row)
            if window.event_count:
                delay = (window.end_s - events.t[window.begin:window.stop]) * 1000
                delay_arrays.append(delay)
                output_delay_arrays.append(delay + processing_ms)
        previous, previous_time = frame, window.reference_s
    signature.update(json.dumps(vo.poses, sort_keys=True).encode())
    expected = int(np.searchsorted(events.t, end_s, side="left"))
    if limit is None and consumed != expected:
        raise RuntimeError("scheduler lost or duplicated input events")
    pct = lambda a, q: float(np.percentile(a, q)) if len(a) else None
    delays = np.concatenate(delay_arrays) if delay_arrays else np.empty(0)
    output_delays = np.concatenate(output_delay_arrays) if output_delay_arrays else np.empty(0)
    stats = {"processed_events": consumed, "representations": windows, "total_processing_ms": float(sum(processing)),
             "processing_ms_p50": pct(processing, 50), "processing_ms_p95": pct(processing, 95), "stage_totals_ms": stages,
             "accumulation_delay_ms_p50": pct(delays, 50), "accumulation_delay_ms_p95": pct(delays, 95),
             "replay_delay_plus_compute_ms_p95": pct(output_delays, 95), "deterministic_signature": signature.hexdigest()}
    target = protocol.get("budget", {}).get("target_compute_fraction")
    stats["compute_budget_overrun_fraction"] = float(np.mean(np.asarray(utilizations) > target)) if target is not None and utilizations else None
    return stats, rows, vo.poses, processing


def score_segments(poses: list[dict], ground_truth: PoseSeries, end_s: float, evaluation: dict) -> tuple[dict, dict]:
    segments = []
    for segment in sorted({p["segment"] for p in poses}):
        selected = [p for p in poses if p["segment"] == segment]
        times = np.array([p["time_s"] for p in selected])
        segments.append({"segment": segment, "pose_count": len(selected), "start_s": float(times[0]), "end_s": float(times[-1]),
                         "span_s": float(times[-1] - times[0]),
                         "supported_time_s": float(np.diff(times)[np.diff(times) <= evaluation["pose_max_gap_s"]].sum())})
    if not segments:
        return {"status": "no_initialized_trajectory", "segments": [], "primary_time_coverage": 0., "all_segment_time_coverage": 0.}, {}
    primary = max(segments, key=lambda s: (s["span_s"], -s["start_s"]))
    selected = [p for p in poses if p["segment"] == primary["segment"]]
    series = PoseSeries(np.array([p["time_s"] for p in selected]), np.array([p["T_world_camera"] for p in selected]))
    metrics, detail = evaluate_trajectory(series, ground_truth, **evaluation)
    metrics.update({"segments": segments, "primary_segment": primary["segment"],
                    "primary_time_coverage": primary["supported_time_s"] / end_s,
                    "all_segment_time_coverage": sum(s["supported_time_s"] for s in segments) / end_s,
                    "primary_segment_selection": "longest temporal span, earliest on ties; no error-based selection",
                    "metric_scope": "one primary segment; independently initialized segments are never stitched or separately aligned into a whole-clip score"})
    return metrics, detail


def run_worker(clip_dir: str | Path, method: str, protocol_path: str | Path, output_dir: str | Path) -> dict:
    import resource
    p = load_protocol(protocol_path)
    if method not in p["methods"]:
        raise ValueError("method is absent from protocol")
    cv2.setNumThreads(1); cv2.ocl.setUseOpenCL(False)
    events, calibration, manifest, gt_path = load_clip(clip_dir)
    end_s = manifest["normalized_interval_end_s"]
    run_pass(events, calibration, end_s, method, p, limit=p["warmup_windows"], collect=False)
    repetitions, all_processing, first_rows, first_poses = [], [], None, None
    wall_times = []
    for repetition in range(p["repetitions"]):
        start = perf_counter()
        stats, rows, poses, processing = run_pass(events, calibration, end_s, method, p, collect=repetition == 0)
        wall_times.append((perf_counter() - start) * 1000)
        repetitions.append(stats); all_processing.extend(processing)
        if repetition == 0:
            first_rows, first_poses = rows, poses
    # Ground truth is accessed only after every estimation repetition has ended.
    gt = PoseSeries.load(gt_path)
    gt = PoseSeries(gt.times - float(manifest["first_selected_source_timestamp_s"]), gt.poses)
    metrics, trajectory = score_segments(first_poses, gt, end_s, p["evaluation"])
    total = np.array([r["total_processing_ms"] for r in repetitions])
    summary = {"schema_version": 1, "method": method, "clip_id": Path(clip_dir).name, "dataset": manifest,
               "protocol_sha256": sha256_file(protocol_path), "protocol": p, "environment": environment(),
               "calibration_applied": "distortion corrected on image bearings; PnP uses calibrated distorted pixels",
               "pose_convention": "T_world_camera; independent monocular gauge per segment; no ground truth in estimator",
               "processed_events_per_repetition": repetitions[0]["processed_events"], "representations": repetitions[0]["representations"],
               "processed_events_all_repetitions": sum(r["processed_events"] for r in repetitions), "events_dropped": 0,
               "total_processing_ms_per_repetition": total.tolist(), "total_processing_ms_median": float(np.median(total)),
               "total_processing_ms_min": float(total.min()), "total_processing_ms_max": float(total.max()),
               "processing_ms_p50": float(np.percentile(all_processing, 50)), "processing_ms_p95": float(np.percentile(all_processing, 95)),
               "wall_pass_ms_per_repetition": wall_times, "stage_totals_ms_per_repetition": [r["stage_totals_ms"] for r in repetitions],
               "compute_budget_overrun_fraction_per_repetition": [r["compute_budget_overrun_fraction"] for r in repetitions],
               "accumulation_delay_ms_p50": repetitions[0]["accumulation_delay_ms_p50"], "accumulation_delay_ms_p95": repetitions[0]["accumulation_delay_ms_p95"],
               "replay_delay_plus_compute_ms_p95": repetitions[0]["replay_delay_plus_compute_ms_p95"],
               "vo_status_counts": dict(Counter(r["vo_status"] for r in first_rows)),
               "flow_status_counts": dict(Counter(r["flow_status"] for r in first_rows)),
               "tracking_losses": sum(r["vo_status"] == "tracking_lost" for r in first_rows),
               "pose_samples": len(first_poses), "repeat_signatures": [r["deterministic_signature"] for r in repetitions],
               "repeat_geometry_and_schedule_identical": len({r["deterministic_signature"] for r in repetitions}) == 1,
               "evaluation": metrics,
               "timing_scope": "online scheduling+count image+common image flow+mapped VO+controller; excludes loading, warmup, metrics, diagnostics/export/plotting and accumulation wait",
               "delay_scope": "event replay waiting time plus measured per-window compute, excluding I/O; not hardware capture-to-output latency",
               "energy_measured": False}
    out = Path(output_dir); out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "windows.csv", first_rows)
    (out / "poses.json").write_text(json.dumps(first_poses, indent=2, allow_nan=False) + "\n")
    (out / "primary_trajectory.json").write_text(json.dumps(trajectory, indent=2, allow_nan=False) + "\n")
    supported = (gt.times >= 0) & (gt.times <= end_s)
    (out / "reference_trajectory.json").write_text(json.dumps({"times": gt.times[supported].tolist(), "xyz": gt.poses[supported, :3, 3].tolist()}, allow_nan=False) + "\n")
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    summary["worker_peak_rss_mib"] = float(rss / (1024**2 if sys.platform == "darwin" else 1024))
    summary["memory_scope"] = "whole isolated worker: imports, input, warmup, estimation, evaluation and trace aggregation; excludes parent plots"
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    return summary


def run_benchmark(protocol_path: str | Path, data_dir: str | Path, output_dir: str | Path, *, split: str = "test") -> dict:
    p = load_protocol(protocol_path)
    if split not in ("development", "test"):
        raise ValueError("split must be development or test")
    out = Path(output_dir); out.mkdir(parents=True, exist_ok=True)
    summaries = []
    for clip in p[split]:
        clip_dir = Path(data_dir) / clip["id"]
        for method in p["methods"]:
            destination = out / clip["id"] / method
            command = [sys.executable, "-m", "adaptive_event_vo.evaluation.benchmark_worker", "--clip-dir", str(clip_dir),
                       "--method", method, "--protocol", str(protocol_path), "--output-dir", str(destination)]
            subprocess.run(command, check=True)
            result = json.loads((destination / "summary.json").read_text())
            if result["dataset"]["sequence"] != clip["sequence"] or result["dataset"]["requested_source_relative_start_s"] != clip["start_s"] or result["dataset"]["requested_duration_s"] != clip["duration_s"]:
                raise ValueError("prepared clip disagrees with frozen split")
            summaries.append(result)
            print(f"{clip['id']} / {method}: {result['representations']} windows, primary coverage {result['evaluation']['primary_time_coverage']:.1%}, ATE {result['evaluation'].get('ate_rmse_m')}", flush=True)
    for clip in p[split]:
        subset = [s for s in summaries if s["clip_id"] == clip["id"]]
        if len({s["processed_events_per_repetition"] for s in subset}) != 1:
            raise RuntimeError("methods did not consume identical events")
    fields = ["clip_id", "method", "events", "representations", "ate_rmse_m", "rpe_translation_rmse_m", "rpe_rotation_rmse_deg", "primary_time_coverage", "tracking_losses", "total_processing_ms_median", "total_processing_ms_min", "total_processing_ms_max", "processing_ms_p50", "processing_ms_p95", "accumulation_delay_ms_p95", "worker_peak_rss_mib"]
    rows = []
    for s in summaries:
        row = {k: s.get(k) for k in fields}
        row.update({k: s["evaluation"].get(k) for k in ("ate_rmse_m", "rpe_translation_rmse_m", "rpe_rotation_rmse_deg", "primary_time_coverage")})
        row["events"] = s["processed_events_per_repetition"]
        rows.append(row)
    write_csv(out / "comparison.csv", rows, fields)
    report = {"schema_version": 1, "protocol_sha256": sha256_file(protocol_path), "split": split,
              "protocol": p, "runs": summaries, "energy_measured": False,
              "conclusion_scope": "small frozen-interval study; fragment metrics require coverage/failure context"}
    (out / "benchmark.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    from adaptive_event_vo.visualization.research import plot_research
    plot_research(out, report)
    return report
