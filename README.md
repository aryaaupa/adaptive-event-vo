# Adaptive Event VO

A small research framework for studying how event accumulation affects monocular visual odometry.

**Can a causal window controller reduce processing work while preserving a usable trajectory?**

[Research note](docs/technical_note.md) · [Reproduce the experiments](docs/reproduce.md) · [v0.9.0 release](https://github.com/aryaaupa/adaptive-event-vo/releases/tag/v0.9.0) · [Tests](https://github.com/aryaaupa/adaptive-event-vo/actions/workflows/tests.yml)

The current answer is incomplete. A development-calibrated controller reduces timed processing by **39% and 22%** relative to fixed 25 ms on two new four-second intervals. It also reduces pose availability. All methods repeatedly lose their maps, so these measurements do **not** establish preserved trajectory accuracy.

![Measured processing cost and tracking support on two new temporal intervals](results/figures/budget_comparison.png)

The dashed line is the controller's compute target. Pose availability counts current valid outputs; primary-map support measures how much of the clip belongs to one supported map. Restarting often can make the first number look healthy while the second stays small.

## Run it

Python 3.10+; no GPU or display server required.

```bash
git clone https://github.com/aryaaupa/adaptive-event-vo.git
cd adaptive-event-vo
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
adaptive-event-vo demo --output-dir outputs/demo
```

The demo saves a polarity/event-density visualization from a seeded synthetic recording. It works offline. Run `python -m unittest discover -s tests -v` for implementation checks and `adaptive-event-vo validate-research` for known geometry, map-scale and trajectory-metric checks. Synthetic fixtures verify the implementation; they are not physical sensor simulations.

## Method

```mermaid
flowchart LR
    A[Calibrated events] --> B[Causal window policy]
    B --> C[Polarity count image]
    C --> D[Forward/backward LK]
    D --> E[Two-view bootstrap → landmark/PnP tracking]
    E --> F[Independent map segments]
    D -->|Completed-window motion| B
    E -->|Past tracks and map size| B
```

The estimator uses established image tracking and multiview geometry. The experimental part is the accumulation policy: a bounded density/motion rule, a 40 Hz cadence limit, and a nonnegative cost model fitted only on development traces. The model chooses a duration intended to keep timed processing below half of recording time. It predicts work; it does not guarantee a real-time deadline.

The contribution is an inspectable controller implementation and an evaluation that accounts for missing tracking. Adaptive slicing itself is established prior work. [Related work](docs/related_work.md) explains the connection to ABMOF and event-based feature tracking; [policy equations](docs/budget_policy.md) and [geometry conventions](docs/week4.md) describe this implementation.

## Latest experiment

Development: `shapes_rotation`, source-relative `[5, 7)` s. Follow-up: `boxes_translation` and `boxes_6dof`, `[15, 19)` s, selected before running the new controller. These are new temporal intervals in previously used sequences, not independent environments. Seven policies use the same frontend, estimator and frozen protocol; timing is repeated three times in isolated workers.

| Sequence | Policy | Compute (s) ↓ | Pose available | Primary-map support |
| --- | --- | ---: | ---: | ---: |
| boxes_translation | Fixed 25 ms | 3.22 | 73.1% | 6.2% |
| | Fixed 50 ms | 1.95 | 41.2% | 7.5% |
| | Density + motion | 14.14 | 71.3% | 8.6% |
| | Cadence limit only | 3.15 | 73.1% | 6.2% |
| | Cost budget | 1.98 | 50.9% | 9.1% |
| boxes_6dof | Fixed 25 ms | 3.07 | 80.6% | 17.5% |
| | Fixed 50 ms | 1.77 | 52.5% | 12.5% |
| | Density + motion | 13.68 | 60.8% | 2.1% |
| | Cadence limit only | 3.07 | 80.6% | 17.5% |
| | Cost budget | 2.39 | 66.2% | 13.5% |

Compute is median summed processing time for a four-second clip, excluding loading, warm-up, accumulation wait and scoring. Measurements used an AMD EPYC 9V74 host, Python 3.12.14 and single-threaded OpenCV. The [full table](results/tables/budget_comparison.csv) includes all seven methods, timing ranges, replay delay, workload, memory and fragment ATE/RPE; [JSON](results/tables/budget_benchmark.json) records source hashes and dependencies.

Every policy consumes **all 6,713,532 / 3,884,309 events**. The controller saves work by making fewer representations (90 / 118 versus 160 / 160 for fixed 25 ms), not by discarding events. Fixed 50 ms remains a strong, simpler compute baseline. The cost model misses its per-window 50% compute target on 50% / 63% of windows in the first timing pass; development calibration does not transfer reliably enough for deadline control.

There are **zero shared 20 ms query timestamps** across the fixed-25 ms, density/motion and budgeted primary maps on either clip. A common-support trajectory-error comparison is therefore unavailable. Individual fragment errors remain in the report, but cannot support an accuracy ranking. [Evaluation and failure analysis](docs/evaluation.md).

![Full-clip output availability, including tracking gaps and map restarts](results/figures/budget_availability.png)

The [original study](docs/week5.md) is retained with its own code fingerprints and results. Its density/motion controller increased work without establishing an accuracy benefit. The follow-up addresses that failure rather than replacing the earlier evidence.

## Reproduce the follow-up

```bash
# About 1.5 GB of cached source archives; kept outside Git.
python scripts/prepare_research_data.py --protocol configs/budget_protocol.json \
  --output-dir data/budget_study
adaptive-event-vo benchmark --protocol configs/budget_protocol.json \
  --data-dir data/budget_study --output-dir outputs/budget_study
adaptive-event-vo audit --benchmark-dir outputs/budget_study \
  --data-dir data/budget_study --output-dir outputs/budget_audit \
  --methods fixed_25ms adaptive budgeted
```

The frozen model is already in the protocol. [Full reproduction instructions](docs/reproduce.md) cover the original study, optional development-only recalibration, figure capture and an isolated wheel installation. The release includes source, wheel, research note, talk outline and checksums.

## Where to look

- [`adaptive/budget_controller.py`](src/adaptive_event_vo/adaptive/budget_controller.py): causal duration selection, forecast and infeasibility logging.
- [`motion/odometry.py`](src/adaptive_event_vo/motion/odometry.py): calibrated bootstrap, landmark tracking and explicit map loss.
- [`evaluation/diagnostics.py`](src/adaptive_event_vo/evaluation/diagnostics.py): event ownership, output gaps and common-support scoring.
- [`tests/`](tests): known motion/scale, causal scheduling, failure states, metrics and isolated benchmark checks.
- [Research note](docs/technical_note.md), [milestones](docs/roadmap.md) and [artifact registry](results/README.md): interpretation, development scope and provenance.

The next problem is map survival: local flow confidence frequently remains valid when the geometry loses tracking. There is no bundle adjustment, loop closure, IMU scale or relocalization. The present experiments are short buffered replays; energy and hardware capture-to-output latency are unmeasured. Dataset work should be distinguished from operating or calibrating a physical camera.

Code and synthetic fixtures: [MIT](LICENSE). DAVIS-derived research artifacts: [dataset attribution and separate terms](results/README.md). To cite the software, use [CITATION.cff](CITATION.cff); primary sources are in [references.bib](references.bib).
