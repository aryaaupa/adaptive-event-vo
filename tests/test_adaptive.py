from dataclasses import replace
import unittest

import numpy as np

from adaptive_event_vo.adaptive import ControllerConfig, WindowController
from adaptive_event_vo.adaptive.policies import METHODS, OnlineScheduler
from adaptive_event_vo.adaptive.budget_controller import BudgetConfig
from adaptive_event_vo.datasets import EventStream


def stream(times):
    return EventStream(np.asarray(times), np.zeros(len(times)), np.zeros(len(times)), np.ones(len(times)), 8, 8)


class AdaptiveTests(unittest.TestCase):
    def test_density_and_motion_shorten_windows_and_silence_recovers(self):
        c = WindowController()
        first = c.observe(end_s=.025, duration_s=.025, event_count=20000, speed_px_s=300.)
        self.assertLess(first, .025)
        for i in range(40):
            c.observe(end_s=.1 + i * .05, duration_s=.05, event_count=0, speed_px_s=None)
        self.assertGreater(c.duration_s, .049)
        self.assertTrue(c.log[-1]["motion_fallback"])

    def test_bounds_and_step_limits_under_alternating_activity(self):
        c = WindowController()
        previous = c.duration_s
        for i in range(100):
            value = c.observe(end_s=(i + 1) * .05, duration_s=.05, event_count=0 if i % 2 else 100000, speed_px_s=0 if i % 2 else 10000)
            self.assertGreaterEqual(value, .005); self.assertLessEqual(value, .05)
            self.assertGreaterEqual(value, previous / 2 - 1e-12)
            self.assertLessEqual(value, previous * 2 + 1e-12)
            previous = value

    def test_ablations_ignore_the_disabled_signal(self):
        for mode in ("density", "motion"):
            a, b = WindowController(mode=mode), WindowController(mode=mode)
            a.observe(end_s=.025, duration_s=.025, event_count=100, speed_px_s=0.)
            b.observe(end_s=.025, duration_s=.025, event_count=100 if mode == "density" else 20000, speed_px_s=900 if mode == "density" else 0.)
            self.assertEqual(a.duration_s, b.duration_s)

    def test_every_policy_conserves_events_and_requires_feedback(self):
        events = stream([0, 0, .001, .01, .01, .02, .099, .1])
        for method in METHODS:
            with self.subTest(method=method):
                s = OnlineScheduler(events, method=method, end_s=.1, config=ControllerConfig(target_events=2), budget=BudgetConfig())
                indices, references = [], []
                while (w := s.next_window()) is not None:
                    with self.assertRaises(ValueError): s.next_window()
                    indices.extend(range(w.begin, w.stop)); references.append(w.reference_s)
                    s.observe(w, None)
                self.assertEqual(indices, list(range(7)))
                self.assertTrue(np.all(np.diff(references) > 0))

    def test_future_events_cannot_change_completed_decisions(self):
        prefix = np.arange(0, .201, .001)
        a = stream(np.r_[prefix, np.arange(.3, .5, .001)])
        b = stream(np.r_[prefix, np.repeat(.3, 1000)])
        traces = []
        for events in (a, b):
            s = OnlineScheduler(events, method="adaptive", end_s=.5)
            trace = []
            while (w := s.next_window()) is not None and w.end_s <= .2:
                decision = s.observe(w, 100.)
                trace.append((w.start_s, w.end_s, w.event_count, decision))
            traces.append(trace)
        self.assertEqual(traces[0], traces[1])

    def test_count_timeout_and_duplicate_burst(self):
        s = OnlineScheduler(stream([0, 0, 0, .099]), method="fixed_count", end_s=.1, config=ControllerConfig(target_events=2))
        first = s.next_window(); self.assertEqual(first.event_count, 3)
        self.assertGreater(first.end_s, 0); s.observe(first, None)
        silence = s.next_window(); self.assertEqual(silence.event_count, 0)
        self.assertAlmostEqual(silence.end_s - silence.start_s, .05)

    def test_invalid_observations_and_configuration(self):
        for changes in ({"min_s": 0}, {"alpha": 0}, {"target_events": 2.5}, {"reference_speed_px_s": float("nan")}, {"max_step_factor": .5}):
            with self.subTest(changes=changes), self.assertRaises(ValueError): replace(ControllerConfig(), **changes)
        c = WindowController(); c.observe(end_s=.025, duration_s=.025, event_count=0, speed_px_s=None)
        with self.assertRaises(ValueError): c.observe(end_s=.025, duration_s=.025, event_count=0, speed_px_s=None)
        with self.assertRaises(ValueError): c.observe(end_s=.05, duration_s=.025, event_count=-1, speed_px_s=0)
