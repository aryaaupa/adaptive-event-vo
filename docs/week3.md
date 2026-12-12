# Week 3 — causal adaptive event processing

The controller and all seven policies are implemented. They share the same event-count representation, image-flow settings, geometric VO, input interval and evaluation protocol. Adaptation changes the number of representations; it does not drop events.

```bash
python scripts/prepare_research_data.py --protocol configs/research_protocol.json
adaptive-event-vo adaptive-study --protocol configs/research_protocol.json \
  --data-dir data/research --output-dir outputs/development
```

The preparation command caches three official DAVIS archives, approximately 1.5 GB in total, and converts only the declared clips. Existing valid archives are reused. No sensor recordings are committed to Git. [Dataset attribution and terms](datasets.md) apply.

## Controller

For a completed window of duration `dt`, count `N`, and reliable median image speed `v` in pixels/s:

```text
rate = N / dt
rate_ema = (1 - gamma) * previous_rate_ema + gamma * rate
rate_used = max(rate_ema, target_events / dt_max)
activity = v / reference_speed
target_dt = target_events / (rate_used * (1 + motion_weight * activity))
smoothed_dt = (1 - alpha) * previous_dt + alpha * target_dt
next_dt = clamp(smoothed_dt, previous_dt / step_factor, previous_dt * step_factor)
next_dt = clamp(next_dt, dt_min, dt_max)
```

The initial window is 25 ms, with 5–50 ms bounds, 5,000 target events, reference speed 150 px/s, motion weight 1, smoothing alpha 0.5, rate EMA gamma 0.3 and a maximum factor-of-two duration change. The rate floor makes zero-event windows recover toward the maximum duration. Low-confidence or missing flow sets activity to zero and records a fallback; it does not create a zero-motion estimate. The final truncated window may be shorter than the nominal minimum because the recording ends.

The controller observes only a completed window. Its input contains neither future events nor camera poses/ground truth. The next duration is chosen after that observation, and the trace stores `decision_observed_until_s` and `next_duration_s`. Offline binary searches simulate closing a window at its declared event-time deadline. Tests change future events while requiring earlier window decisions to remain identical.

This is causal information use in buffered offline replay. It does not enforce wall-clock real-time deadlines. Processing time, accumulation wait, and their replay sum are recorded separately.

## Policies and ablations

| Name | Definition |
| --- | --- |
| `fixed_10ms`, `fixed_25ms`, `fixed_50ms` | Exhaustive fixed-duration windows |
| `fixed_count` | Close at the 5,000th event, or a 50 ms timeout during sparse periods |
| `density_only` | Smoothed observed density; motion activity disabled |
| `motion_only` | Fixed nominal event rate; observed motion controls duration |
| `adaptive` | Combined observed density and motion |

For fixed-count windows, same-timestamp bursts are consumed together and may exceed the target count. A 1 microsecond duration floor prevents a zero-time window for a burst at the left boundary. A count-triggered window includes its closing timestamp; the following window starts after the already-consumed event indices. Timeout/fixed/adaptive endpoints are exclusive. The explicit recording endpoint is always exclusive. These policies preserve all selected events exactly once, including duplicates and silence.

The fixed-count baseline therefore has a count target, tie handling and a timeout; it is not claimed to contain exactly 5,000 events in every window. It is distinct from the controller, which chooses a duration using past observations.

## Evidence and scope

[Development results](../results/tables/controller_study.json) and [window-policy figure](../results/figures/controller_study.png) include all three fixed durations, fixed count, both single-signal ablations and the combined controller. Per-window traces are regenerated under `outputs/development/`; they include durations, actual counts, flow status, geometry status, causal feedback and stage timing.

Tests cover bounds, slew limits, zero events, sudden/alternating activity, disabled signals, missing flow, exact endpoint ownership, count ties, timeout silence, feedback ordering and future-input invariance. Every method's processed-event count is checked against the selected recording interval.

Changing frame count is not evidence of fewer input events, lower power, or preserved trajectory accuracy. The real-sequence accuracy comparison and its limitations are documented in [Week 5](week5.md). The controller is a candidate research contribution; novelty relative to existing adaptive event-processing work has not been established.
