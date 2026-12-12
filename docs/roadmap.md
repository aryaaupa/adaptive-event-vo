# Six-week implementation tracker

**20 / 24 implementation tasks complete (83% rounded).** Weeks 1–5 have functioning code, tests and reproducible evidence. The research hypothesis is not established: real-data VO is fragmented, and low-coverage fragment errors do not demonstrate preserved whole-clip accuracy. Week 6 remains open.

## Week 1 — Dataset ingestion and event visualization · 4/4

- [x] Create an installable Python package, CLI, environment instructions and CI configuration.
- [x] Implement CSV/NPZ loading, explicit timestamp units and validation.
- [x] Visualize polarity, spatial/temporal event density and accumulation windows.
- [x] Add a small synthetic recording and automated loader, representation and demo tests.

**Deliverable:** `adaptive-event-vo demo` produces a headless event-viewer report and provenance JSON; dataset documentation and a committed example accompany it. A real sensor recording and interactive GUI are not part of this deliverable.

## Week 2 — Fixed-window motion baseline · 4/4

- [x] Implement complete 10/25/50 ms scheduling with final-window and boundary tests.
- [x] Add optical-flow/correspondence estimation with confidence masks and declared reference timestamps.
- [x] Validate known image displacement and failure cases on controlled synthetic pairs.
- [x] Run a documented real-event clip with calibration metadata and save a reproducible motion baseline.

**Deliverable:** one command that runs a fixed-window motion baseline; flow validation is kept distinct from VO validation.

**Evidence:** [Week 2 reproduction and limitations](week2.md), four known-translation checks, three explicit failure cases, fractional-warp unit validation and a real `shapes_rotation` development clip with equal event workloads across all three durations. The original Week 2 artifacts retain their image-motion-only scope; current geometry is documented in Week 4.

## Week 3 — Adaptive event processing · 4/4

- [x] Implement causal event-rate and past-motion activity estimation.
- [x] Implement the bounded, smoothed controller with startup and missing-flow fallbacks.
- [x] Test causality, sparse windows, rate changes, bounds and stability.
- [x] Compare fixed-count, density-only, motion-only and combined schedules with actual workload counters.

**Deliverable:** a controller study with frozen configurations, causal logs, and no trajectory claims before Week 4 validation.

**Evidence:** [Week 3](week3.md), development ablations, exact processed-event counters and future-input invariance tests.

## Week 4 — Visual odometry pipeline · 4/4

- [x] Validate the supplied calibration/clock contract, distortion correction and coordinate conventions.
- [x] Estimate relative camera poses from verified correspondences with degeneracy handling.
- [x] Maintain timestamped map-based trajectories and record tracking loss and independent reinitialization.
- [x] Validate ATE/RPE, global scale alignment and ground-truth association against known transformations.

**Deliverable:** a traceable estimated-versus-ground-truth trajectory on a documented real sequence, with scale/coverage limitations disclosed.

**Evidence:** [Week 4](week4.md), landmark/PnP scale tests, idealized rendered-motion validation and real primary-segment trajectory figures. This is a working baseline with limited real-data tracking coverage, not validated full-trajectory robustness or physical sensor calibration.

## Week 5 — Experiments and benchmarking · 4/4

- [x] Freeze the final development/test splits, configurations and common evaluation protocol.
- [x] Run all five baseline/adaptive policies on the same test intervals.
- [x] Measure processing time, replay delay, total compute, event workload, worker memory and tracking coverage with repeated timing.
- [x] Publish per-sequence results, ablations, failures and an accuracy–computation figure with a coverage gate.

**Deliverable:** reproducible evidence that supports or rejects the controller hypothesis.

**Evidence:** [Week 5](week5.md), two test sequences, three timing repetitions per policy, all seven methods, primary-segment coverage and complete failure counts. Current outcomes do not establish an adaptive advantage; the exploratory/debugging history and limits are disclosed.

## Week 6 — Research presentation and release · 0/4

- [ ] Review related adaptive event-processing work and state the precise contribution.
- [ ] Update the README with measured figures, honest conclusions and limitations.
- [ ] Document full reproduction from data conversion to evaluation artifacts.
- [ ] Run a clean-install check, review public artifacts and prepare a versioned release.

**Deliverable:** a small inspectable research repository with substantiated claims and a credible next research question.
