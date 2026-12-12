import contextlib
import copy
from dataclasses import asdict
import io
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from adaptive_event_vo.cli import main
from adaptive_event_vo.adaptive.budget_controller import BudgetConfig
from adaptive_event_vo.datasets import save_events
from adaptive_event_vo.datasets.calibration import CameraCalibration
from adaptive_event_vo.datasets.ground_truth import PoseSeries
from adaptive_event_vo.datasets.motion_fixture import translated_events
from adaptive_event_vo.evaluation.benchmark import load_protocol, score_segments
from adaptive_event_vo.evaluation.diagnostics import audit_benchmark
from adaptive_event_vo.provenance import sha256_file

PROTOCOL = Path(__file__).resolve().parents[1] / "configs/research_protocol.json"


class ResearchBenchmarkTests(unittest.TestCase):
    def test_full_comparison_exports_equal_workload_and_isolated_memory(self):
        protocol = load_protocol(PROTOCOL)
        budget = asdict(BudgetConfig(fit_report_sha256="0" * 64, development_report_sha256="1" * 64))
        protocol.update({"protocol_version": 2, "budget": budget, "repetitions": 1, "warmup_windows": 1, "methods": ["fixed_10ms", "adaptive", "budgeted_cadence", "budgeted"], "development": [],
                         "test": [{"id": "fixture", "sequence": "synthetic", "start_s": 0, "duration_s": .02}]})
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory); clip = root / "data/fixture"; clip.mkdir(parents=True)
            save_events(translated_events(), clip / "events.npz")
            (clip / "groundtruth.txt").write_text("\n".join(f"{t} {t} 0 0 0 0 0 1" for t in np.arange(0, .031, .005)))
            camera = CameraCalibration(128, 96, 100, 100, 64, 48, (0, 0, 0, 0, 0))
            metadata = {"events_file": "events.npz", "events_sha256": sha256_file(clip / "events.npz"), "width": 128, "height": 96, "timestamp_unit": "us",
                        "groundtruth_file": "groundtruth.txt", "groundtruth_sha256": sha256_file(clip / "groundtruth.txt"), "calibration": camera.to_dict(),
                        "first_selected_source_timestamp_s": "0", "normalized_interval_end_s": .02, "sequence": "synthetic", "requested_source_relative_start_s": 0, "requested_duration_s": .02}
            (clip / "manifest.json").write_text(json.dumps(metadata)); (root / "protocol.json").write_text(json.dumps(protocol))
            code = main(["benchmark", "--protocol", str(root / "protocol.json"), "--data-dir", str(root / "data"), "--output-dir", str(root / "out")])
            self.assertEqual(code, 0)
            result = json.loads((root / "out/benchmark.json").read_text())
            self.assertEqual(len({r["processed_events_per_repetition"] for r in result["runs"]}), 1)
            self.assertTrue(all(r["events_dropped"] == 0 and r["worker_peak_rss_mib"] > 0 and r["repeat_geometry_and_schedule_identical"] for r in result["runs"]))
            for name in ("accuracy_compute.png", "trajectories.png", "window_policies.png"):
                self.assertTrue((root / "out" / name).read_bytes().startswith(b"\x89PNG"))
            audit = audit_benchmark(root / "out", root / "audit", data_dir=root / "data")
            self.assertTrue(audit["valid_accounting"])
            self.assertFalse(audit["common_support"][0]["eligible_for_whole_clip_comparison"])

    def test_segment_selection_uses_duration_not_smallest_error(self):
        t = np.arange(0, 1.001, .01); truth = np.tile(np.eye(4), (len(t), 1, 1)); truth[:, 0, 3] = t
        gt = PoseSeries(t, truth)
        records = []
        for segment, times in ((0, np.arange(.1, .301, .01)), (1, np.arange(.4, .901, .01))):
            for time in times:
                pose = np.eye(4); pose[:3, 3] = [time, 0 if segment == 0 else .1 * np.sin(time * 30), 0]
                records.append({"segment": segment, "time_s": float(time), "T_world_camera": pose.tolist()})
        evaluation = load_protocol(PROTOCOL)["evaluation"]
        metrics, _ = score_segments(records, gt, 1, evaluation)
        self.assertEqual(metrics["primary_segment"], 1)
        self.assertAlmostEqual(metrics["primary_time_coverage"], .5)
        self.assertAlmostEqual(metrics["all_segment_time_coverage"], .7)

    def test_protocol_prevents_split_leakage_and_unknown_settings(self):
        original = load_protocol(PROTOCOL)
        cases = []
        p = copy.deepcopy(original); p["test"][0]["sequence"] = p["development"][0]["sequence"]; cases.append(p)
        p = copy.deepcopy(original); p["methods"] = ["future_guess"]; cases.append(p)
        p = copy.deepcopy(original); p["controller"]["alpha"] = 0; cases.append(p)
        p = copy.deepcopy(original); p["evaluation"]["rpe_lag_s"] = 0; cases.append(p)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "protocol.json"
            for p in cases:
                path.write_text(json.dumps(p))
                with self.assertRaises((ValueError, TypeError)): load_protocol(path)
