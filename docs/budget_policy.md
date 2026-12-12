# A work budget for event accumulation

The original controller targeted 5,000 events per representation. On high-rate clips this shortened windows and increased both representation count and processing work. The new policy adds two constraints: no more than 40 representations per second, and a development-calibrated prediction of processing cost.

This is a work-budget experiment. It is not a real-time scheduler or a power controller.

## Cost model

For a proposed next duration `dt` in seconds:

```text
predicted_ms = safety * (b + c_event * rate_ema * dt / 1000
                          + c_track * accepted_tracks / 100
                          + c_map * map_points / 100)
```

The rate, accepted-track count and map size come from the completed window. No future event count, ground-truth pose or measured test error is supplied to the controller.

Nonnegative least squares fits the four coefficients from development traces. The first 60% of each trace is used for fitting, the remaining 40% for chronological timing validation. A safety factor is the 95th percentile of the training actual/predicted ratio, bounded below by one. It is not a calibrated probability guarantee under distribution shift. The fitted per-event coefficient is a predictor in correlated observations, not an isolated measurement of algorithmic complexity.

The saved calibration uses the original `shapes_rotation` development experiment, with source CSV/report/code hashes preserved. It uses 496 training rows and 337 validation rows. Validation MAE is 3.886 ms. Those timing errors condition on observed event volume; the new experiment separately measures forecast errors when the controller must predict the next event volume.

## Choosing the duration

The original density/motion controller first proposes a duration. The budgeted version raises it to at least 25 ms. For the fitted model, write the non-event cost as `B_ms` and the event-rate contribution as `E_fraction`:

```text
E_fraction = safety * c_event * rate_ema / 1,000,000
required_dt = B_ms / (1000 * (target_fraction - E_fraction))
```

The target fraction is 0.5, meaning predicted timed processing should occupy at most half the recording interval on one processing thread. The chosen duration respects the existing 50 ms maximum and factor-of-two change limit. If the denominator is nonpositive, the required duration exceeds the maximum, or the slew limit prevents meeting the target, the trace records an infeasible prediction. It does not silently label an overrun as success.

The 40 Hz limit is deterministic, apart from the last truncated window. The compute constraint is model-based and can be wrong. Measured per-window compute fractions and overrun rates are reported for every policy, including the fixed baselines.

## Ablation and protocol

`budgeted_cadence` applies only the representation-rate limit. `budgeted` applies both the rate limit and the cost prediction. Both retain the original image frontend and map estimator. This isolates whether a simple cadence limit accounts for any observed reduction in work.

The follow-up uses source-relative `[15, 19)` s in `boxes_translation` and `boxes_6dof`, selected before running this controller on them. These are new time intervals in previously used sequences, not new environments. Original results remain in their original files.

```bash
# Optional recalibration on a different host; changes the resulting protocol.
adaptive-event-vo fit-cost-model --development-dir outputs/development \
  --output outputs/local_cost_fit.json
python scripts/make_budget_protocol.py --fit outputs/local_cost_fit.json \
  --output outputs/local_budget_protocol.json
```

For the published experiment, use the checked-in [budget protocol](../configs/budget_protocol.json) and [calibration report](../results/tables/cost_model_fit.json). Refit only for a deliberately new experiment; do not refit against the new test error table.
