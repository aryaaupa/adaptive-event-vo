# Adaptive Event VO

**Research question:** Can a causal event-window controller use recent event density and motion activity to improve the accuracy–computation trade-off of monocular event-based visual odometry?

**Weeks 1–5 are implemented:** validated event ingestion, fixed/count/adaptive scheduling, confidence-filtered image motion, calibrated map-based monocular VO, and a reproducible real-data comparison with ablations. Real trajectories remain fragmented. **An adaptive improvement in whole-clip accuracy versus computation has not been established.**

## Architecture

```mermaid
flowchart LR
    A["Events<br/>x, y, t, polarity"] --> B["Validate timestamps<br/>sensor size and calibration"]
    B --> C["Fixed / event count /<br/>causal adaptive windows"]
    C --> D["Fixed-scale<br/>event-count images"]
    D --> E["Confidence-filtered<br/>image correspondences"]
    E --> F["Calibrated two-view bootstrap<br/>landmarks + PnP tracking"]
    E -->|"Completed-window density and motion"| C
    F --> G["Segmented camera trajectory<br/>explicit loss and reinitialization"]
    G --> H["Sim3 ATE · fixed-lag RPE<br/>coverage · compute · delay · workload · RSS"]
```

All stages above work. The proposed contribution is the causal accumulation policy and its controlled comparison; the underlying LK, multiview geometry and trajectory alignment use established methods. Novelty relative to prior adaptive event-processing research remains to be assessed.

## Quick start

Python 3.10+, NumPy, OpenCV headless, SciPy and Matplotlib. No GPU or display server is required.

```bash
git clone https://github.com/aryaaupa/adaptive-event-vo.git
cd adaptive-event-vo
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .

# Offline implementation checks; no sensor dataset download.
python -m unittest discover -s tests -v
adaptive-event-vo demo --output-dir outputs/demo
adaptive-event-vo validate-flow
adaptive-event-vo validate-research
```

`demo` generates, reloads and visualizes a seeded event stream. `validate-flow` checks known count-image displacements and missing-texture failures. `validate-research` checks distorted geometry, landmark/PnP scale, pure-rotation failure, known Sim(3)/RPE transforms and a rendered 3D image-to-trajectory example. These synthetic fixtures are implementation tests, not physical event-camera simulations.

### Reproduce the real-data study

```bash
# Approximately 1.5 GB of source ZIP archives; cached under ignored data/.
python scripts/prepare_research_data.py --protocol configs/research_protocol.json

adaptive-event-vo adaptive-study --protocol configs/research_protocol.json \
  --data-dir data/research --output-dir outputs/development

adaptive-event-vo benchmark --protocol configs/research_protocol.json \
  --data-dir data/research --output-dir outputs/research_test

python scripts/capture_research_results.py --update-readme
```

The shared [protocol](configs/research_protocol.json) fixes the splits, intervals, all seven policies, estimator settings, seed, three timing repetitions, warm-up, RPE lag and coverage gate. Each clip/policy runs in a separate worker. Source data and full per-window/pose traces stay outside Git; the capture script rejects incomplete, mixed or stale result fingerprints.

For one policy:

```bash
adaptive-event-vo run-vo --clip-dir data/research/boxes_6dof_test \
  --method fixed_10ms --protocol configs/research_protocol.json \
  --output-dir outputs/single_vo
```

See [Week 3: controller](docs/week3.md), [Week 4: geometry and metrics](docs/week4.md), and [Week 5: reproduction and experiment limits](docs/week5.md). The [reference direct dependencies](requirements-reference.txt) describe the saved Python 3.12 run; they are not a transitive lockfile.

## Measured evidence

Development uses `shapes_rotation` `[5, 7)` s. Test clips use `boxes_translation` and `boxes_6dof` `[5, 9)` s. The final configurations are shared across methods. This is an exploratory study with disclosed implementation debugging, not an independently sealed blind benchmark or a full-dataset result.

**Errors below describe only the longest supported trajectory segment**, aligned once with a global Sim(3). Primary coverage measures supported pose time over the entire clip; independently initialized maps are never stitched. The predeclared gate for an accuracy/computation conclusion is 70% primary coverage. A smaller error on a shorter fragment is not evidence of better whole-clip accuracy.

<!-- RESEARCH_RESULTS_START -->

| Test sequence | Policy | Fragment ATE (m) | RPE m / deg | Primary coverage | Median compute (ms) | Events | Windows |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| boxes_translation | 10 ms | 0.018 | 0.021 / 1.681 | 23.5% | 6646.8 | 3,027,649 | 400 |
| boxes_translation | 25 ms | 0.033 | 0.077 / 3.656 | 22.5% | 2950.3 | 3,027,649 | 160 |
| boxes_translation | 50 ms | 0.042 | 0.112 / 4.385 | 17.5% | 1610.1 | 3,027,649 | 80 |
| boxes_translation | count | 0.013 | 0.101 / 4.073 | 9.1% | 12564.2 | 3,027,649 | 609 |
| boxes_translation | adaptive | 0.047 | 0.108 / 5.097 | 11.5% | 12856.2 | 3,027,649 | 649 |
| boxes_6dof | 10 ms | 0.315 | 0.118 / 5.488 | 90.5% | 6345.9 | 4,341,803 | 400 |
| boxes_6dof | 25 ms | 0.122 | 0.150 / 4.962 | 50.6% | 3090.8 | 4,341,803 | 160 |
| boxes_6dof | 50 ms | 0.017 | 0.039 / 2.597 | 11.3% | 1750.7 | 4,341,803 | 80 |
| boxes_6dof | count | 0.029 | 0.067 / 3.781 | 8.4% | 16761.7 | 4,341,803 | 869 |
| boxes_6dof | adaptive | 0.054 | 0.180 / 6.434 | 15.4% | 14133.6 | 4,341,803 | 789 |

<!-- RESEARCH_RESULTS_END -->

With this configuration, the adaptive policy produces **649 / 789 windows** on the two test clips, versus **160 / 160** for fixed 25 ms. Its supported primary coverage is **11.5% / 15.4%**, versus **22.5% / 50.6%**, with higher measured computation. The current experiment therefore provides a negative result for this controller/estimator combination, not an efficiency improvement.

The [full CSV](results/tables/research_comparison.csv) also includes density-only and motion-only ablations, timing ranges, p50/p95 processing time, accumulation wait, memory and tracking losses. The [machine-readable report](results/tables/research_benchmark.json) preserves all source hashes, configuration, segment statistics, alignment scale and matched-pair counts. Null RPE means insufficient supported fixed-lag pairs, not zero error.

![Estimated versus ground-truth trajectories with explicit primary-segment coverage](results/figures/research_trajectories.png)

**Trajectory figure.** World x–y projection of the full ground-truth clip and each method's aligned primary segment. Disconnected maps and missing poses are not filled. Calibration is applied to point geometry; midpoint poses remain an approximation for accumulated event images.

![Primary-segment error versus measured compute with coverage labels and timing ranges](results/figures/accuracy_compute.png)

**Accuracy/computation figure.** Total processing time shows the median and range over three repetitions. Labels show primary time coverage; × marks methods below the 70% coverage gate. Fragment errors at different supported intervals do not define a reliable accuracy Pareto frontier. These results do not establish an adaptive VO advantage.

![Causal duration schedules and actual representation workload on the development clip](results/figures/controller_study.png)

**Controller study.** Fixed, count-triggered, density-only, motion-only and combined policies on the development clip. Every policy consumes the same 437,670 events; representation counts change. See [the complete development report](results/tables/controller_study.json).

Original evidence remains available: [Week 1 event visualization](results/figures/event_stream.png), [Week 2 real image-motion baseline](docs/week2.md), [known flow validation](results/tables/flow_validation.json), and [new geometry/trajectory validation](results/tables/research_validation.json). Their saved package versions retain their original provenance.

## What is implemented

- **Data contracts:** named CSV/NPZ arrays, explicit timestamp units and dimensions, integer timestamp subtraction before conversion, polarity validation and source hashes. Official DAVIS clips are converted without unpacking full archives.
- **Causal scheduling:** completed-window rate EMA and image speed choose the next bounded duration. Count ties, sparse timeouts, empty windows and terminal endpoints have tested ownership rules. [Equations and ablations](docs/week3.md).
- **Calibrated VO:** persistent landmark tracking, RANSAC two-view initialization with cheirality/parallax/reprojection support, map-scale PnP updates, keyframe triangulation, and independent segments after loss. No ground-truth scale enters the estimator. [Geometry and conventions](docs/week4.md).
- **Auditable evaluation:** one primary-segment Sim(3), time-based RPE, support/gap-aware association, complete failure traces, event conservation, isolated-worker peak RSS, recorded stage timing, and input/configuration/implementation fingerprints. [Protocol and limitations](docs/week5.md).

The test suite covers causality, bounds, count bursts, known pixel/subpixel shifts, corrupted correspondence failure, distortion, scale consistency, map loss/reinitialization, alignment/reflection, SLERP, temporal support, known relative errors and an isolated-worker comparison. [GitHub Actions](https://github.com/aryaaupa/adaptive-event-vo/actions/workflows/tests.yml) runs tests and synthetic demos on Python 3.10 and 3.12.

## Scope and limitations

Real-data map survival is the main unresolved limitation. The estimator has no bundle adjustment, loop closure, inertial scale or relocalization into a previous map. Low parallax, repetitive/planar scenes, event accumulation artifacts and landmark loss can produce short or biased trajectories. Synthetic success does not establish real-sensor robustness.

This is buffered offline event replay. Computation is timed separately from event accumulation wait; the replay sum is not measured hardware latency. Energy is unmeasured. Peak RSS describes the whole worker, including imports/input/diagnostics, rather than only the map. Shared-host timing has measured variability. Dataset-based work does not establish hands-on camera operation or physical calibration experience.

## Repository map

```text
src/adaptive_event_vo/
├── adaptive/          # Controller and online window policies
├── datasets/          # Validated events, DAVIS conversion, calibration, ground truth
├── representations/   # Polarity count frames and occupancy images
├── motion/            # Sparse LK and calibrated map/PnP odometry
├── evaluation/        # Baseline, isolated benchmark workers, validation, ATE/RPE
└── visualization/     # Diagnostic and research figures
configs/               # Explicit fixed-window and research protocols
scripts/               # Data preparation, runs and fingerprint-checked capture
tests/                 # Network-free unit/integration tests
docs/                  # Methods, reproducibility and milestones
results/               # Selected measured summaries and figures
```

**20 of 24 implementation tasks complete.** [The roadmap](docs/roadmap.md) distinguishes completed engineering deliverables from the unproven research hypothesis. Week 6's related-work/novelty review, presentation and formal release remain open. Reliable full-trajectory correspondence/map tracking is the next research priority.

Code and project-generated synthetic fixtures use the [MIT License](LICENSE). DAVIS data and derived research artifacts retain [separate attribution and CC BY-NC-SA 3.0 terms](results/README.md). Raw datasets and temporary outputs are excluded from Git.
