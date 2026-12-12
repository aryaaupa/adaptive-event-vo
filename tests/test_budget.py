import csv
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from adaptive_event_vo.adaptive import ControllerConfig
from adaptive_event_vo.adaptive.budget_controller import BudgetConfig, BudgetedController, CostModel
from adaptive_event_vo.adaptive.policies import OnlineScheduler
from adaptive_event_vo.datasets import EventStream
from adaptive_event_vo.evaluation.cost_model import fit_cost_model


class BudgetTests(unittest.TestCase):
    def test_known_constant_cost_selects_correct_duration(self):
        c = BudgetedController(ControllerConfig(), BudgetConfig(model=CostModel(intercept_ms=20)))
        c.observe(end_s=.025, duration_s=.025, event_count=5000, speed_px_s=400.)
        self.assertAlmostEqual(c.duration_s, .04)
        self.assertAlmostEqual(c.log[-1]["predicted_compute_fraction"], .5)
        self.assertTrue(c.log[-1]["predicted_budget_feasible"])

    def test_event_cost_units_and_infeasibility(self):
        c = BudgetedController(ControllerConfig(), BudgetConfig(model=CostModel(intercept_ms=20, per_kilo_event_ms=.5)))
        c.observe(end_s=.025, duration_s=.025, event_count=5000, speed_px_s=None)
        self.assertAlmostEqual(c.duration_s, .05)
        self.assertAlmostEqual(c.log[-1]["predicted_next_processing_ms"], 25.)
        self.assertTrue(c.log[-1]["predicted_budget_feasible"])
        c = BudgetedController(ControllerConfig(), BudgetConfig(model=CostModel(intercept_ms=10, per_kilo_event_ms=5)))
        c.observe(end_s=.025, duration_s=.025, event_count=5000, speed_px_s=None)
        self.assertEqual(c.duration_s, .05)
        self.assertIsNone(c.log[-1]["required_model_duration_s"])
        self.assertFalse(c.log[-1]["predicted_budget_feasible"])

    def test_cadence_ablation_does_not_enforce_the_cost_model(self):
        c = BudgetedController(ControllerConfig(), BudgetConfig(model=CostModel(intercept_ms=1000)), use_cost_model=False)
        c.observe(end_s=.025, duration_s=.025, event_count=20000, speed_px_s=1000.)
        self.assertEqual(c.duration_s, .025)
        self.assertFalse(c.log[-1]["cost_model_enforced"])

    def test_rate_cap_and_event_conservation(self):
        times = np.arange(0, 1, .0001)
        events = EventStream(times, np.zeros(len(times)), np.zeros(len(times)), np.ones(len(times)), 8, 8)
        scheduler = OnlineScheduler(events, method="budgeted", end_s=1., budget=BudgetConfig())
        windows = []
        while (window := scheduler.next_window()) is not None:
            windows.append(window); scheduler.observe(window, 2000., accepted_tracks=20, map_points=30)
        self.assertLessEqual(len(windows), 40)
        self.assertEqual(sum(w.event_count for w in windows), len(events))
        self.assertTrue(all(w.end_s - w.start_s >= .025 - 1e-12 for w in windows[:-1]))

    def test_invalid_budget_configuration(self):
        for change in ({"maximum_representation_hz": 0}, {"target_compute_fraction": 2}, {"target_compute_fraction": float("nan")}):
            with self.assertRaises(ValueError): replace(BudgetConfig(), **change)
        with self.assertRaises(ValueError): CostModel(per_kilo_event_ms=-1)
        with self.assertRaises(ValueError): BudgetedController(ControllerConfig(), BudgetConfig(maximum_representation_hz=10))

    def test_fit_uses_development_only_with_chronological_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); path = root / "dev/fixed_25ms"; path.mkdir(parents=True)
            rows = []
            for i in range(40):
                rows.append({"event_count": 1000 + 1000 * (i % 4), "accepted_tracks": 20 + i % 7, "map_points": 30 + i % 5, "processing_ms": 0})
            for i in range(1, len(rows)):
                rows[i]["processing_ms"] = 4 + .2 * rows[i]["event_count"] / 1000 + .3 * rows[i - 1]["accepted_tracks"] / 100 + .1 * rows[i - 1]["map_points"] / 100
            with (path / "windows.csv").open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
            report = {"split": "development", "protocol": {"development": [{"id": "dev"}]}, "protocol_sha256": "a" * 64,
                      "runs": [{"clip_id": "dev", "method": "fixed_25ms", "environment": {"opencv_threads": 1}}]}
            (root / "benchmark.json").write_text(json.dumps(report))
            result = fit_cost_model(root, root / "fit.json")
            np.testing.assert_allclose([result["model"][k] for k in ("intercept_ms", "per_kilo_event_ms", "per_hundred_track_ms", "per_hundred_landmark_ms")], [4, .2, .3, .1], atol=1e-7)
            self.assertEqual(result["training_rows"], 23)
            self.assertEqual(result["validation_rows"], 16)
            self.assertFalse(result["uses_ground_truth"]); self.assertFalse(result["uses_test_traces"])
            report["split"] = "test"; (root / "benchmark.json").write_text(json.dumps(report))
            with self.assertRaises(ValueError): fit_cost_model(root, root / "rejected.json")
