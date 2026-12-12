import unittest

import numpy as np

from adaptive_event_vo.datasets import EventStream
from adaptive_event_vo.evaluation.diagnostics import common_support, sample_positions, trace_diagnostics


class DiagnosticTests(unittest.TestCase):
    def test_common_support_does_not_refit_away_known_position_error(self):
        t = np.arange(0, 1.001, .02); xyz = np.column_stack([t, t * 0, t * 0])
        trajectories = {"a": {"times": t.tolist(), "estimated_xyz": (xyz + [.1, 0, 0]).tolist()},
                        "b": {"times": t.tolist(), "estimated_xyz": (xyz + [.2, 0, 0]).tolist()}}
        result = common_support(trajectories, {"times": t, "xyz": xyz}, end_s=1)
        self.assertTrue(result["eligible_for_whole_clip_comparison"])
        self.assertAlmostEqual(result["ate_on_common_queries_m"]["a"], .1)
        self.assertAlmostEqual(result["ate_on_common_queries_m"]["b"], .2)

    def test_disjoint_fragments_return_no_common_error(self):
        t = np.arange(0, 1.001, .02); xyz = np.column_stack([t, t * 0, t * 0])
        a, b = t <= .2, t >= .8
        trajectories = {"a": {"times": t[a], "estimated_xyz": xyz[a]}, "b": {"times": t[b], "estimated_xyz": xyz[b]}}
        result = common_support(trajectories, {"times": t, "xyz": xyz}, end_s=1)
        self.assertEqual(result["matched_queries"], 0)
        self.assertEqual(result["status"], "insufficient_common_support")
        self.assertIsNone(result["ate_on_common_queries_m"]["a"])

    def test_gap_and_extrapolation_rejection(self):
        times = [0, .1, .9, 1.]; xyz = np.column_stack([times, np.zeros(4), np.zeros(4)])
        _, valid = sample_positions(times, xyz, np.array([-.1, 0, .05, .5, 1, 1.1]), .11)
        self.assertEqual(valid.tolist(), [False, True, True, False, True, False])

    def test_availability_uses_time_and_checks_exact_event_ownership(self):
        events = EventStream(np.array([0, .1, .2, .3]), np.zeros(4), np.zeros(4), np.ones(4), 8, 8)
        rows = []
        for i in range(3):
            rows.append({"start_s": i / 10, "end_s": (i + 1) / 10, "event_count": 1, "pose_valid": i == 1,
                         "vo_status": "tracked" if i == 1 else "bootstrap_anchor", "flow_status": "ok", "right_closed": False,
                         "decision_observed_until_s": (i + 1) / 10})
        summary = {"dataset": {"normalized_interval_end_s": .3}, "processed_events_per_repetition": 3, "representations": 3}
        result = trace_diagnostics(rows, summary, events)
        self.assertTrue(result["valid_accounting"])
        self.assertAlmostEqual(result["online_pose_availability_fraction"], 1 / 3)
        self.assertAlmostEqual(result["longest_no_pose_interval_s"], .1)
        rows[0]["right_closed"] = True
        rows[1]["decision_observed_until_s"] = .21
        result = trace_diagnostics(rows, summary, events)
        self.assertFalse(result["valid_accounting"])
        self.assertTrue(any("ownership" in x for x in result["violations"]))
        self.assertTrue(any("feedback" in x for x in result["violations"]))
