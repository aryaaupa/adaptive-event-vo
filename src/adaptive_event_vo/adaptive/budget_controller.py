"""Development-calibrated work prediction and a causal representation-rate cap."""

from dataclasses import dataclass, field
import math

from .window_controller import ControllerConfig, WindowController


@dataclass(frozen=True)
class CostModel:
    intercept_ms: float = 5.
    per_kilo_event_ms: float = 0.
    per_hundred_track_ms: float = 0.
    per_hundred_landmark_ms: float = 0.
    safety_factor: float = 1.

    def __post_init__(self):
        values = (self.intercept_ms, self.per_kilo_event_ms, self.per_hundred_track_ms, self.per_hundred_landmark_ms, self.safety_factor)
        if not all(math.isfinite(v) for v in values) or min(values[:4]) < 0 or self.safety_factor < 1:
            raise ValueError("cost coefficients must be finite/nonnegative and safety factor >= 1")

    def predict_ms(self, events: float, tracks: int, landmarks: int) -> float:
        return self.safety_factor * (self.intercept_ms + self.per_kilo_event_ms * events / 1000
                                    + self.per_hundred_track_ms * tracks / 100 + self.per_hundred_landmark_ms * landmarks / 100)


@dataclass(frozen=True)
class BudgetConfig:
    maximum_representation_hz: float = 40.
    target_compute_fraction: float = .5
    model: CostModel = field(default_factory=CostModel)
    fit_report_sha256: str | None = None
    development_report_sha256: str | None = None

    def __post_init__(self):
        if not math.isfinite(self.maximum_representation_hz) or self.maximum_representation_hz <= 0:
            raise ValueError("representation rate must be finite and positive")
        if not math.isfinite(self.target_compute_fraction) or not 0 < self.target_compute_fraction <= 1:
            raise ValueError("compute fraction must be in (0,1]")
        if not isinstance(self.model, CostModel):
            raise ValueError("budget model must be a CostModel")

    @classmethod
    def from_dict(cls, raw):
        values = dict(raw)
        values["model"] = CostModel(**values["model"])
        return cls(**values)


class BudgetedController(WindowController):
    def __init__(self, config: ControllerConfig, budget: BudgetConfig, *, use_cost_model=True):
        super().__init__(config)
        self.budget, self.use_cost_model = budget, use_cost_model
        self.cadence_floor_s = 1 / budget.maximum_representation_hz
        if self.cadence_floor_s > config.max_s:
            raise ValueError("representation-rate floor exceeds the maximum window")
        self.duration_s = max(self.duration_s, self.cadence_floor_s)

    def observe(self, *, accepted_tracks=0, map_points=0, **observation):
        for value in (accepted_tracks, map_points):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError("feature/landmark counts must be nonnegative integers")
        previous = self.duration_s
        super().observe(**observation)
        model, budget = self.budget.model, self.budget
        fixed_cost = model.predict_ms(0, accepted_tracks, map_points)
        event_fraction = model.safety_factor * model.per_kilo_event_ms * self.rate_ema / 1e6
        denominator = budget.target_compute_fraction - event_fraction
        required = fixed_cost / (1000 * denominator) if denominator > 0 else math.inf
        target = max(self.duration_s, self.cadence_floor_s, required if self.use_cost_model else 0.)
        self.duration_s = min(self.config.max_s, previous * self.config.max_step_factor, target)
        prediction = model.predict_ms(self.rate_ema * self.duration_s, accepted_tracks, map_points)
        fraction = prediction / (1000 * self.duration_s)
        self.log[-1].update({"next_duration_s": self.duration_s, "predicted_next_processing_ms": prediction,
                             "predicted_compute_fraction": fraction, "predicted_budget_feasible": fraction <= budget.target_compute_fraction + 1e-12,
                             "required_model_duration_s": required if math.isfinite(required) else None,
                             "cost_model_enforced": self.use_cost_model, "representation_floor_s": self.cadence_floor_s})
        return self.duration_s
