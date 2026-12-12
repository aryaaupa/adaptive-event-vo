# Work budgets for event-based visual odometry

Arya Upadhyay · Adaptive Event VO, v0.9.0 · December 2026

## Research question and finding

Can causal event accumulation reduce processing work while preserving a usable monocular trajectory? This project implements an event-count-image frontend, calibrated map-based odometry and window policies under a common evaluation protocol. A follow-up policy adds a development-fitted cost model and a representation-rate limit.

On two new four-second intervals, the cost-budget policy reduces timed processing by 39% and 22% against fixed 25 ms. Pose availability falls from 73% to 51% and from 81% to 66%. Primary-map support stays below 18% for both methods. There is no common query support across the three main policies' primary maps, so preserved accuracy is not established. This is evidence about work and failure behavior on short buffered recordings, not an energy or state-of-the-art VO result.

## Context and contribution

Adaptive event slicing predates this work. Liu and Delbruck's ABMOF adapts slices within a block-matching optical-flow system [1]. Kueng et al. combine image-based feature detection with asynchronous event tracking and VO [2]. Here, sparse LK operates between accumulated event-count images; it is not an implementation of their asynchronous tracker. The survey by Gallego et al. places these alternatives in the broader event-vision literature [3].

The contribution is a small inspectable implementation: a causal work-budget controller, a cadence-only ablation, and an audit that distinguishes frequent pose outputs from continuous map support. The study uses the public DAVIS recordings and ground truth described by Mueggler et al. [4]. It does not claim that adaptive accumulation itself is novel.

## Estimator and scheduling

Events have validated coordinates, polarity and monotonically nondecreasing timestamps. Integer timestamp subtraction precedes conversion to seconds. Each policy owns a contiguous partition of the same event stream, including empty windows, terminal intervals and timestamp ties. Every event is consumed exactly once per repetition.

Fixed-scale polarity count images are clipped and blurred with shared settings. Forward/backward LK gives correspondences. Calibrated two-view initialization applies robust essential geometry, cheirality, parallax and reprojection checks. Triangulated landmarks provide a consistent arbitrary monocular scale within a map; PnP updates and keyframe triangulation maintain it. Loss starts an independent segment. No ground-truth pose or scale enters estimation.

The original adaptive rule uses completed-window event-rate EMA and image-motion activity. High event density can shorten its windows enough to increase representation overhead. The follow-up adds a 25 ms duration floor and predicts next-window processing from event rate, accepted tracks and map size. Its nonnegative model is fitted on the original development traces: the first 60% of each trace for fitting, the last 40% for timing validation (496/337 rows). A training-residual safety factor is applied. Chronological validation MAE is 3.886 ms, conditional on observed event volume.

The controller solves for a duration whose predicted processing fraction is at most 0.5, bounded by the existing 50 ms maximum and factor-of-two slew limit. It logs infeasibility rather than treating an unattainable prediction as a guarantee. The cadence-only ablation applies the 25 ms floor without the cost constraint. Both use past observations only. The exact equations and frozen coefficients are in [the policy document](budget_policy.md).

## Protocol

Development is shapes_rotation, source-relative [5, 7) s. The original tests used boxes_translation and boxes_6dof [5, 9) s. The follow-up uses [15, 19) s in those same two sequences, selected before running the new policy. Model coefficients and policy bounds are not fitted on follow-up errors. These intervals test temporal transfer within previously seen sequences; they do not test generalization to independent scenes.

Seven methods share the estimator: fixed 10/25/50 ms, fixed event count, density/motion adaptive, cadence-only, and cost-budget. Three repetitions run in isolated workers, with seeded geometry and recorded schedule/geometry signatures. Timing reports median and range, not an inferential confidence interval. Measurements used Python 3.12.14, NumPy 2.3.5, OpenCV 4.14.0, SciPy 1.17.0 and an AMD EPYC 9V74 shared host, with OpenCV restricted to one thread.

Processing time sums scheduling, representation, image motion, odometry and controller stages. It excludes source loading, warm-up, accumulation wait, scoring and export. Peak RSS includes the whole worker. Replay wait plus processing is not measured camera capture latency. Energy is not measured. Protocol, input, dependency and implementation hashes are recorded in the machine-readable reports.

## Tracking support before error ranking

Pose availability is duration-weighted current valid output state over the whole clip. It does not retrospectively fill a bootstrap gap. Primary support is supported time in the longest independent map; interpolation rejects gaps over 100 ms. New maps are never stitched into a single trajectory.

ATE aligns one primary segment with one Sim(3), chosen by temporal span rather than error. RPE uses a 0.2 s lag on a 20 ms grid. For shared-support analysis, each method retains that original alignment: no refitting on the intersection. At least 0.5 s common support is required to report a common error; a whole-clip conclusion additionally requires 70% common and per-method primary support.

In both original clips, the five main primary maps have zero common grid queries. In both follow-up clips, fixed 25 ms, density/motion and cost-budget likewise have zero common queries. Fragment ATE/RPE remain available for debugging, but their different motion intervals do not establish an accuracy ranking.

## Follow-up results

For boxes_translation, median processing is 3.22 s (fixed 25 ms), 1.95 s (fixed 50 ms), 14.14 s (density/motion), 3.15 s (cadence-only) and 1.98 s (cost-budget). Cost-budget produces 90 representations versus fixed 25 ms's 160. Its pose availability is 50.9% and primary support 9.1%, versus 73.1% and 6.2% for fixed 25 ms.

For boxes_6dof, the corresponding processing times are 3.07, 1.77, 13.68, 3.07 and 2.39 s. Cost-budget produces 118 representations rather than 160. Its availability is 66.2% and primary support 13.5%, versus 80.6% and 17.5% for fixed 25 ms. Fixed 50 ms is therefore an essential simpler comparator, with lower processing time on both intervals.

![Processing cost and tracking support for all seven policies. The dashed line is the 0.5 compute-fraction target; the lower panels distinguish pose availability from primary-map support.](../results/figures/budget_comparison.png)

All policies process the same 6,713,532 and 3,884,309 events. Savings come from fewer representations and associated estimation calls, not event removal. The new policy's measured compute fraction exceeds 0.5 on 50% and 62.7% of windows in the first repetition. Forecast MAE rises to 10.26 and 7.22 ms, versus 3.89 ms for the development timing validation. Those errors include next-window event-rate prediction and changed tracking states. The model is useful as a work heuristic here, but insufficient as a deadline guarantee.

Cadence-only produces the same schedule and geometry as fixed 25 ms on these intervals, so its small timing difference should be read as timing variation. The additional cost constraint changes the schedule. All policy repetitions preserve their deterministic geometry/schedule signatures.

## Failure analysis and next experiment

The original density/motion policy loses tracking 41 and 29 times; 41 and 28 of those losses occur despite accepted image flow. On the new intervals it loses tracking 31 and 33 times, with 30 and 32 losses despite accepted flow. Local correspondence acceptance therefore does not imply a surviving geometric map. This association does not identify one causal threshold or prove how to fix it.

![Full-clip output-state lanes expose tracking gaps and independent map restarts instead of showing only the best fragment.](../results/figures/budget_availability.png)

The next useful checkpoint is stronger landmark geometry and long-map tracking on development sequences, before further scheduling search. The estimator currently lacks bundle adjustment, inertial scale, loop closure and relocalization. A later evaluation should add longer recordings, independent scenes, established event-VO comparators and measured power. The current work establishes a reproducible code/data study, not hands-on camera operation or physical calibration experience.

## Reproduction and references

The repository's frozen budget protocol reproduces the published controller without refitting. The [reproduction guide](reproduce.md) covers data conversion, benchmark/audit commands, figure capture and isolated installation. The v0.9.0 release provides a wheel, source distributions, this note, a talk outline, a source manifest and SHA-256 checksums. Raw sensor recordings are excluded and retain their source license.

[1] M. Liu and T. Delbruck. ABMOF: A Novel Optical Flow Algorithm for Dynamic Vision Sensors. 2018. [arXiv:1805.03988](https://arxiv.org/abs/1805.03988).

[2] B. Kueng, E. Mueggler, G. Gallego and D. Scaramuzza. Low-Latency Visual Odometry using Event-based Feature Tracks. IROS, 2016. [Author PDF](https://rpg.ifi.uzh.ch/docs/IROS16_Kueng.pdf).

[3] G. Gallego et al. Event-based Vision: A Survey. IEEE TPAMI, 2022. [DOI:10.1109/TPAMI.2020.3008413](https://doi.org/10.1109/TPAMI.2020.3008413).

[4] E. Mueggler, H. Rebecq, G. Gallego, T. Delbruck and D. Scaramuzza. The Event-Camera Dataset and Simulator: Event-based Data for Pose Estimation, Visual Odometry, and SLAM. IJRR 36(2), 142-149, 2017. [arXiv:1610.08336](https://arxiv.org/abs/1610.08336).
