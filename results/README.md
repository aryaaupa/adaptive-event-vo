# Results and provenance

These are generated measurements, including failed tracking. Full window/pose traces are regenerated under ignored `outputs/`; recordings remain under ignored `data/`.

## Follow-up: v0.9.0

| Artifact | What it records |
| --- | --- |
| `tables/cost_model_fit.json` | Development-only timing fit, chronological validation, source hashes and coefficients |
| `tables/budget_benchmark.json`, `tables/budget_comparison.csv` | Seven methods on two new temporal intervals, three timing repetitions |
| `tables/budget_audit.json`, `tables/budget_failures.csv` | Exact event accounting, output availability, map losses and common support |
| `figures/budget_comparison.png`, `figures/budget_availability.png` | Measured work/support and complete output-state lanes |
| `tables/baseline_audit.json`, `tables/baseline_failures.csv`, `figures/baseline_availability.png` | New analysis of the original experiment, retaining its historical worker fingerprint |

The [capture script](../scripts/capture_extension_results.py) verifies the frozen protocol, complete method coverage and code/input fingerprints before selecting these files. The audit separately identifies analysis code and source worker code. Reanalysis does not turn historical runs into measurements from the new version.

The follow-up consumes all events, reduces representation/estimator calls and lowers pose availability relative to fixed 25 ms. Fragmented maps have insufficient shared support for an accuracy ranking. See [the research note](../docs/technical_note.md) and [evaluation definitions](../docs/evaluation.md).

## Retained earlier studies

| Artifact | Historical scope |
| --- | --- |
| `ingestion_demo.json`, `figures/event_stream.png` | Week 1 synthetic ingestion, package 0.1.0 |
| `tables/flow_validation.json`, `figures/flow_validation.png` | Week 2 known count-image translations |
| `tables/shapes_rotation_baseline.json`, `tables/shapes_rotation_methods.csv`, `figures/fixed_window_baseline.png` | Week 2 image-motion-only run, package 0.2.0 |
| `tables/research_validation.json` | Known 3D geometry, map scale, metrics and rendered-motion checks, package 0.5.0 |
| `tables/controller_study.json`, `tables/controller_comparison.csv`, `figures/controller_study.png` | Original development ablations, package 0.5.0 |
| `tables/research_benchmark.json`, `tables/research_comparison.csv` | Original two-clip experiment, package 0.5.0 |
| `figures/research_trajectories.png`, `figures/accuracy_compute.png` | Original primary-segment trajectories and coverage-gated error/work figure |

Original reports retain their own code/configuration hashes and conclusions. They were not regenerated or overwritten for the follow-up. Their experiment context is documented in [Week 5](../docs/week5.md). The [original capture script](../scripts/capture_research_results.py) checks its input/code fingerprints; reproducing historical timings requires the corresponding source version and environment, not relabelling old output.

Timing, replay delay and whole-worker RSS have the scopes stated in each report. Energy and physical capture-to-output latency are unmeasured. Segment ATE/RPE use one longest primary map with one Sim(3), rather than stitching independently scaled maps into a whole-clip estimate.

## Attribution

Synthetic fixtures and their figures are project-generated under MIT. DAVIS-derived artifacts carry attribution to E. Mueggler, H. Rebecq, G. Gallego, T. Delbruck and D. Scaramuzza, *The Event-Camera Dataset and Simulator: Event-based Data for Pose Estimation, Visual Odometry, and SLAM*, IJRR 36(2), 142–149, 2017. [Dataset source](https://rpg.ifi.uzh.ch/davis_data.html); [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/).

No raw event clip, source ground-truth file, intensity image or dataset archive is committed to Git or bundled in the release.
