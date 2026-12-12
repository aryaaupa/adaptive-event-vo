# Development milestones

These labels track implementation stages, not nine elapsed calendar weeks. A completed stage means its code and evidence are available; it does not mean the research hypothesis succeeded.

| Stage | What was built | Evidence |
| --- | --- | --- |
| Week 1 | Validated event loading, synthetic stream and saved viewer | [Data contract](datasets.md), [event figure](../results/figures/event_stream.png) |
| Week 2 | Fixed-window image-motion baseline | [Checks, real clip and limitations](week2.md) |
| Week 3 | Causal density/motion windowing and ablations | [Controller study](week3.md) |
| Week 4 | Calibrated monocular map/PnP VO and trajectory metrics | [Geometry and validation](week4.md) |
| Week 5 | Repeated real-data comparison with workload and coverage | [Original experiments](week5.md) |
| Week 6 | Related work, research note, talk and release tooling | [Literature](related_work.md), [note](technical_note.md), [talk](talk.md) |
| Week 7 | Whole-clip availability, failure accounting and shared-support audit | [Evaluation](evaluation.md), [original audit](../results/tables/baseline_audit.json) |
| Week 8 | Development-fitted cost model and cadence-only ablation | [Policy](budget_policy.md), [frozen fit](../results/tables/cost_model_fit.json) |
| Week 9 | New temporal comparison, isolated installation and versioned artifacts | [Results](../results/tables/budget_benchmark.json), [reproduction](reproduce.md), [release](https://github.com/aryaaupa/adaptive-event-vo/releases/tag/v0.9.0) |

## What remains open

The cost budget reduces work against fixed 25 ms on the follow-up intervals, with lower pose availability. Continuous tracking and preserved accuracy remain unresolved. Fixed 50 ms also remains competitive on compute.

The next experiment should investigate why accepted image tracks fail to sustain landmark geometry. A useful checkpoint is long-map tracking on development sequences before another policy search. Any subsequent controller change needs a fresh evaluation interval and a declared shared-support protocol. New scenes, longer recordings, measured power and comparison against an established event-VO system would be stronger external validation than adding more scheduling variants.
