"""Online exhaustive schedulers; only completed-window feedback changes policy."""

from decimal import Decimal
import math

import numpy as np

from adaptive_event_vo.datasets.loader import EventStream
from adaptive_event_vo.datasets.windows import TimeWindow
from .window_controller import ControllerConfig, WindowController
from .budget_controller import BudgetConfig, BudgetedController

METHODS = ("fixed_10ms", "fixed_25ms", "fixed_50ms", "fixed_count", "density_only", "motion_only", "adaptive", "budgeted_cadence", "budgeted")


class OnlineScheduler:
    def __init__(self, events: EventStream, *, method: str, end_s: float, config: ControllerConfig = ControllerConfig(), budget: BudgetConfig | None = None):
        if method not in METHODS or not math.isfinite(end_s) or end_s <= 0:
            raise ValueError("invalid method or exclusive recording endpoint")
        self.events, self.method, self.end_s, self.config = events, method, end_s, config
        self.left, self.begin, self.index = 0.0, 0, 0
        mode = {"density_only": "density", "motion_only": "motion", "adaptive": "combined"}.get(method)
        self.controller = WindowController(config, mode) if mode else None
        if method in ("budgeted", "budgeted_cadence"):
            if budget is None:
                raise ValueError("budgeted policies require an explicit calibrated budget configuration")
            self.controller = BudgetedController(config, budget, use_cost_model=method == "budgeted")
        self.pending = None

    def next_window(self) -> TimeWindow | None:
        if self.pending is not None:
            raise ValueError("observe the completed window before requesting another")
        if self.left >= self.end_s:
            return None
        if self.index >= 1_000_000:
            raise ValueError("schedule exceeds one million windows")
        duration = self.controller.duration_s if self.controller else {
            "fixed_10ms": .01, "fixed_25ms": .025, "fixed_50ms": .05, "fixed_count": self.config.max_s,
        }.get(self.method)
        # Fixed boundaries use the exact index, avoiding cumulative float drift.
        nominal = float(Decimal(str(duration)) * (self.index + 1)) if self.method.startswith("fixed_") and self.method != "fixed_count" else float(Decimal(str(self.left)) + Decimal(str(duration)))
        right = min(nominal, self.end_s)
        closed = False
        if self.method == "fixed_count":
            nth = self.begin + self.config.target_events - 1
            if nth < len(self.events) and self.events.t[nth] < right:
                # Same-timestamp bursts close together. A 1 us floor prevents a
                # zero-duration window when a burst occurs at the left endpoint.
                right = min(right, max(float(self.events.t[nth]), self.left + 1e-6))
                closed = right < self.end_s and right < nominal
        if right <= self.left:
            raise ValueError("window bounds are below floating-point time precision")
        stop = int(np.searchsorted(self.events.t, right, side="right" if closed else "left"))
        window = TimeWindow(self.index, self.left, right, self.begin, stop, closed, right < nominal)
        self.pending = window
        return window

    def observe(self, window: TimeWindow, speed_px_s: float | None, *, accepted_tracks=0, map_points=0) -> dict | None:
        if window is not self.pending:
            raise ValueError("feedback must correspond to the pending window")
        decision = None
        if self.controller:
            observation = dict(end_s=window.end_s, duration_s=window.end_s - window.start_s,
                               event_count=window.event_count, speed_px_s=speed_px_s)
            if isinstance(self.controller, BudgetedController):
                observation.update(accepted_tracks=accepted_tracks, map_points=map_points)
            self.controller.observe(**observation)
            decision = self.controller.log[-1]
        self.left, self.begin, self.index = window.end_s, window.stop, window.index + 1
        self.pending = None
        return decision
