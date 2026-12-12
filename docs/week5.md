# Week 5 — reproducible accuracy and computation study

This release runs a small, versioned development/test study of all five principal policies and two adaptive ablations. It reports failures as experimental outcomes. It does not claim a full-dataset benchmark, a blind evaluation, lower energy use, or an established adaptive VO improvement.

## Reproduce

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
adaptive-event-vo validate-research
python scripts/prepare_research_data.py --protocol configs/research_protocol.json

adaptive-event-vo adaptive-study --protocol configs/research_protocol.json \
  --data-dir data/research --output-dir outputs/development

adaptive-event-vo benchmark --protocol configs/research_protocol.json \
  --data-dir data/research --output-dir outputs/research_test

python scripts/capture_research_results.py
```

The preparation step downloads/caches about 1.5 GB across three source archives. Conversion streams each archive only through the requested clip end; raw archives, converted NPZ files and ground truth remain in ignored `data/`. Each worker loads the converted clip into RAM. Figure generation and traces go to ignored `outputs/`; the capture script selects compact, fingerprint-checked public summaries and figures.

The baseline in `run-vo` and every benchmark policy share representation, flow, calibration, geometry and evaluation settings. `scripts/run_benchmark.py` is a wrapper for the same CLI. Optional direct dependency pins are in [requirements-reference.txt](../requirements-reference.txt); this is not a transitive lockfile.

## Recorded protocol

[configs/research_protocol.json](../configs/research_protocol.json) declares the sequence splits, exact intervals, methods, controller and VO settings, seed, repetitions, warm-up, association gaps, fixed RPE lag, segment-selection rule and coverage gate. Its SHA-256 and the implementation SHA-256 are stored in every run. Unknown settings and overlapping development/test sequence names are rejected.

| Split | Sequence | Source-relative interval | Events per policy |
| --- | --- | --- | ---: |
| Development | `shapes_rotation` | [5, 7) s | 437,670 |
| Test | `boxes_translation` | [5, 9) s | 3,027,649 |
| Test | `boxes_6dof` | [5, 9) s | 4,341,803 |

The development/test sequence names are disjoint, and final run settings are identical across test methods. Early implementation-debug runs were inspected during development; a corrupted-correspondence regression led to a stronger initialization gate. The final comparison was rerun with the corrected code and common configuration. This is an exploratory research study, not an independently sealed blind benchmark. No threshold was selected by minimizing the reported test ATE.

Principal policies are fixed 10/25/50 ms, event-count target, and combined adaptive density/motion. Density-only and motion-only ablations are included. Every policy consumes all selected events exactly once; event-count ties and sparse timeouts follow [Week 3](week3.md). Source archive, event, calibration and ground-truth hashes are retained. Event counts are measured, not inferred from window durations.

## Timing, delay and workload

Each clip/policy runs in a fresh Python worker, with one OpenCV thread, OpenCL disabled and RANSAC seed 7. Three initial windows warm up an independent estimator/controller which is then discarded. Each of three measured passes starts with fresh state and the same seed. Schedule/geometry signatures disclose whether passes reproduce exactly.

The measured stages are scheduling, event-count image construction, common image-flow estimation, calibrated mapped VO and adaptive feedback. Per-window time includes all five stages. Input decoding/loading, warm-up, ground-truth evaluation, diagnostic aggregation, serialization and plots are excluded. Stage totals, p50/p95 window time, per-repetition summed compute, median/min/max total compute and separate wall-pass time are saved. The range is measured timing variability, not a confidence interval.

Actual event accumulation wait is `window_end - event_time`. Event-weighted median/p95 wait and p95 of wait plus measured per-window compute are recorded. The latter is a buffered replay proxy, not hardware capture-to-output latency, and it excludes I/O. Hardware deadlines and energy consumption are unmeasured.

Input/processed events, representations, geometry statuses and losses are recorded separately. Shorter windows can increase representation/estimator overhead while consuming exactly the same number of events. The cap/log transform changes representation intensity but does not remove input events from the processed-event count.

## Memory

Peak RSS is read from the operating system in each isolated clip/policy worker. It includes imports, input arrays, warm-up, estimation, evaluation and trace aggregation, and excludes the parent plotting process. It is a whole-worker peak, not a measurement of only the VO map or an allocation profiler. Using isolated workers prevents a prior policy's peak from contaminating a later policy's memory result. CPU model, visible CPU count, platform, package versions and thread settings are recorded; runs on a shared host remain subject to load variation.

## Accuracy and failures

The [Week 4 protocol](week4.md) defines camera/world conventions, clock association, distortion correction, map scale, one primary-segment Sim(3), ATE and fixed-time-lag RPE. Segment selection uses temporal span, never the smallest error. Full ground truth and the aligned primary segment are shown; disconnected maps are not joined into a complete trajectory. Every window and failure remains in the raw output.

The predeclared primary supported-time coverage gate is **70%**. Low-coverage estimates are marked × in the accuracy/computation figure and labelled with their coverage. Their low fragment errors are not evidence of accurate whole-clip tracking, and methods with different successful fragments do not form a defensible accuracy Pareto frontier. A method can also have ATE and null RPE when its segment is too short.

The committed [comparison CSV](../results/tables/research_comparison.csv), [complete compact report](../results/tables/research_benchmark.json), [controller study](../results/tables/controller_study.json), [trajectory figure](../results/figures/research_trajectories.png) and [accuracy/computation figure](../results/figures/accuracy_compute.png) are generated results. Ablations, unfavorable outcomes, processing ranges, memory and losses are included. No best-run timing or error-based sequence exclusion is used.

## Research conclusion and next work

The implementation demonstrates causal scheduling, calibrated mapped monocular estimation and an auditable experiment pipeline. With this frozen configuration, adaptive processing generates 649/789 representations on the two test clips versus 160/160 for fixed 25 ms, and uses more computation while reducing supported primary coverage from 22.5%/50.6% to 11.5%/15.4%. Fixed 10 ms supports 90.5% of the `boxes_6dof` clip but still has 0.315 m primary-segment ATE. The result is negative for the current controller/estimator combination; it does not establish preserved whole-clip accuracy or an adaptive efficiency benefit.

The next technical priority is more reliable event correspondence and map survival, followed by longer intervals, more independent sequences, estimator ablations and repeated measurements on controlled hardware. Novelty review, presentation and a formal release remain Week 6 work.
