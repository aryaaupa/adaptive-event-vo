# Week 4 — calibrated, segmented monocular visual odometry

The pipeline now estimates camera poses from event-derived count images. It uses a triangulated local map to preserve the arbitrary bootstrap scale across PnP updates. It does not integrate one arbitrary unit of translation per frame, use ground truth for scale, or stitch independently initialized maps.

```bash
adaptive-event-vo validate-research --output-dir outputs/research_validation
adaptive-event-vo run-vo --clip-dir data/research/boxes_translation_test \
  --method fixed_25ms --protocol configs/research_protocol.json \
  --output-dir outputs/single_vo
```

Data preparation and the full comparison commands are in [Week 5](week5.md).

## Camera and time conventions

Each exported pose is **`T_world_camera`**: `X_world = R_world_camera X_camera + C_world`. Camera image axes are x right, y down; the optical axis is positive z. Initial camera coordinates define an independent world gauge for each initialized segment. Translation scale is arbitrary within that gauge.

The converter verifies the image dimensions, nine calibration parameters and strictly increasing ground-truth timestamps, and preserves source hashes. Calibration uses `(fx, fy, cx, cy)` and OpenCV radial–tangential coefficients `(k1, k2, p1, p2, k3)`. Event images and LK coordinates remain in distorted pixel space. Correspondences are undistorted into normalized bearings for essential geometry and triangulation; PnP and reprojection use the original pixels with the calibrated distortion model. Known projected/distorted points test this round trip.

DAVIS ground truth is interpreted as camera-to-world positions and xyzw quaternions in the dataset's shared source clock. The stored first selected source event time translates normalized frame times into that clock; there is no fitted time offset. Dataset-provided calibration/time conventions are used, not an independent physical calibration or hardware synchronization measurement.

Count frames represent an accumulation interval. Their midpoint is the declared pose reference time, including final partial windows. This approximates an instantaneous image; motion smear and nonuniform event timing can bias geometry.

## Estimator

1. Start with detected image features at an anchor frame. Track them through subsequent frames with the shared forward/backward LK confidence checks, retaining their anchor coordinates.
2. Estimate a calibrated essential matrix with RANSAC on normalized correspondences. Refit on RANSAC inliers with the eight-point method and project onto the essential-matrix singular-value constraint. Recover rotation/translation, then triangulate into the anchor gauge.
3. Require positive depth in both views, adequate angular parallax, bounded normalized reprojection error, at least 20 usable map points, and usable geometry for at least half the tracked candidates. The defaults require 0.75 degrees parallax and 2 px reprojection tolerance. Low-parallax, rotation-only or weak-consensus cases keep waiting or reset the anchor; they do not insert a pose.
4. After initialization, track landmark pixels and solve calibrated PnP with RANSAC. Require at least 12 inliers and 40% inlier support, refine using LM, and check positive depth and reprojection again. This estimates translation relative to the existing 3D map, preserving the segment's scale.
5. At 0.15 s keyframe intervals, triangulate additional confidence-filtered correspondences using already-estimated keyframe/current poses, excluding pixels close to tracked landmarks. The map is capped at 300 landmarks. No bundle adjustment, loop closure or IMU is implemented.

All settings are explicit in [the shared protocol](../configs/research_protocol.json). Pure rotation can track through an existing map, but it cannot initialize an observable translational baseline. Repetitive texture, planar ambiguity, low parallax, accumulated-event artifacts and sparse feature survival remain failure modes.

## Loss, availability and disconnected segments

Failed PnP terminates the current segment and starts a new bootstrap. The failed frame has no estimated pose. There is no frozen-pose fill, fabricated translation or ground-truth reinitialization. Pose output includes segment ID, reference timestamp and the event-time availability of the estimate.

Bootstrap records its anchor pose retrospectively only when a later frame provides sufficient geometry. Its availability time is the later window end, not the anchor time. This delayed initialization is recorded rather than presented as a zero-latency estimate.

`poses.json` includes every independently initialized segment. `windows.csv` retains waiting/reset/loss states even when no pose is emitted. The primary segment is chosen by **longest temporal span, earliest on ties**, independently of ground truth and error. Only that segment receives one global Sim(3) alignment for the main error score. Other maps are not separately aligned and combined into a whole-clip score. Full ground-truth motion remains visible in the trajectory figure.

## Evaluation

Ground-truth poses are parsed and associated for scoring only after all estimation/timing repetitions have ended; the source file hash is verified when loading the clip. No pose, scale or fitted time offset enters estimation or control. Position association uses linear interpolation, orientation association uses quaternion SLERP, and queries outside ground-truth support or inside gaps over 50 ms are rejected. Estimated-pose interpolation for RPE rejects gaps over 100 ms.

ATE is position RMSE in metres after one global proper Sim(3) fit for the primary segment. The fitted scale, rotation, translation, positional rank, matched/unmatched pose counts and errors are recorded. Static trajectories have unobservable scale and return an explicit status rather than an invented alignment.

RPE compares relative transforms at **0.2 s lag** on a 0.02 s time grid, rather than at a frame-count lag. The same fitted global scale is used; translation RMSE is in metres and rotation RMSE in degrees. Unsupported pairs are omitted and their candidate/matched counts reported. A short segment can have ATE but no valid RPE pairs; its RPE remains null.

Coverage is reported alongside every fragment error. Primary time coverage sums consecutive primary-segment pose intervals no larger than 100 ms and divides by the full selected recording duration. All-segment supported time and individual segment spans are also reported. Fragmented or short estimates cannot pass the declared 70% primary-coverage gate for an accuracy/computation conclusion.

## Validation and evidence

The tests include known scale/rotation/translation alignment, a two-degree known RPE rotation error, fixed-lag units, reflection rejection, clock boundaries, SLERP, gap/extrapolation rejection, stationary scale, distorted bearings, two-view direction, landmark scale through PnP, low-parallax/pure-rotation failure and corrupted-correspondence rejection. A rendered 3D texture exercises image tracking through the complete VO state machine, including map replenishment, deliberate loss and a new independent origin.

[Saved validation](../results/tables/research_validation.json) also records known-transform and rendered-motion checks. These idealized fixtures are implementation validation, not a physical event-camera simulation. [Real trajectories](../results/figures/research_trajectories.png) and [the comparison table](../results/tables/research_comparison.csv) disclose the actual fragmented tracking and error results.
