"""A bounded density/motion policy; no ground truth or future-window input."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class ControllerConfig:
    min_s: float = 0.005
    max_s: float = 0.05
    initial_s: float = 0.025
    target_events: int = 5000
    reference_speed_px_s: float = 150.0
    motion_weight: float = 1.0
    alpha: float = 0.5
    rate_gamma: float = 0.3
    max_step_factor: float = 2.0

    def __post_init__(self):
        values = [self.min_s, self.max_s, self.initial_s, self.reference_speed_px_s,
                  self.motion_weight, self.alpha, self.rate_gamma, self.max_step_factor]
        if not all(math.isfinite(v) for v in values):
            raise ValueError("controller settings must be finite")
        if not 0 < self.min_s <= self.initial_s <= self.max_s or self.reference_speed_px_s <= 0:
            raise ValueError("invalid duration bounds or reference speed")
        if not 0 < self.alpha <= 1 or not 0 < self.rate_gamma <= 1 or self.motion_weight < 0 or self.max_step_factor < 1:
            raise ValueError("invalid smoothing, motion weight or step limit")
        if isinstance(self.target_events, bool) or not isinstance(self.target_events, int) or self.target_events < 1:
            raise ValueError("target_events must be a positive integer")


class WindowController:
    def __init__(self, config: ControllerConfig = ControllerConfig(), mode: str = "combined"):
        if mode not in ("combined", "density", "motion"):
            raise ValueError("controller mode must be combined, density or motion")
        self.config, self.mode = config, mode
        self.duration_s = config.initial_s
        self.rate_ema = config.target_events / config.initial_s
        self.observed_until_s = None
        self.log = []

    def observe(self, *, end_s: float, duration_s: float, event_count: int, speed_px_s: float | None) -> float:
        """Update after a window closes. None means missing/unreliable motion."""
        c = self.config
        if not math.isfinite(end_s) or not math.isfinite(duration_s) or duration_s <= 0 or end_s < duration_s:
            raise ValueError("observation times must be finite and valid")
        if self.observed_until_s is not None and end_s <= self.observed_until_s:
            raise ValueError("observations must have strictly increasing end times")
        if isinstance(event_count, bool) or not isinstance(event_count, int) or event_count < 0:
            raise ValueError("event count must be a nonnegative integer")
        if speed_px_s is not None and (not math.isfinite(speed_px_s) or speed_px_s < 0):
            raise ValueError("speed must be nonnegative and finite, or None")
        rate = event_count / duration_s
        self.rate_ema = (1 - c.rate_gamma) * self.rate_ema + c.rate_gamma * rate
        rate_used = c.target_events / c.initial_s if self.mode == "motion" else max(self.rate_ema, c.target_events / c.max_s)
        activity = 0.0 if speed_px_s is None or self.mode == "density" else speed_px_s / c.reference_speed_px_s
        target = c.target_events / (rate_used * (1 + c.motion_weight * activity))
        proposed = (1 - c.alpha) * self.duration_s + c.alpha * target
        proposed = min(self.duration_s * c.max_step_factor, max(self.duration_s / c.max_step_factor, proposed))
        self.duration_s = min(c.max_s, max(c.min_s, proposed))
        self.observed_until_s = end_s
        self.log.append({"observed_until_s": end_s, "rate_events_s": rate, "rate_ema_events_s": self.rate_ema,
                         "motion_fallback": speed_px_s is None, "activity": activity, "next_duration_s": self.duration_s})
        return self.duration_s
