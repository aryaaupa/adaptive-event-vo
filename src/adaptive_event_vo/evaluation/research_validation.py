"""Known 3D geometry and metric validation independent of real-sequence tuning."""

import json
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from adaptive_event_vo.datasets.calibration import CameraCalibration
from adaptive_event_vo.datasets.ground_truth import PoseSeries
from adaptive_event_vo.motion.odometry import VisualOdometry, bootstrap_geometry, pnp_geometry
from adaptive_event_vo.provenance import environment
from .trajectory_metrics import evaluate_trajectory


def validation_geometry():
    calibration = CameraCalibration(240, 180, 200., 200., 120., 90., (-.12, .03, .001, -.001, 0.))
    rng = np.random.default_rng(23)
    points = rng.uniform([-1.5, -.9, 3], [1.5, .9, 8], (160, 3))
    def project(center, rvec=None):
        rotation = Rotation.from_rotvec(np.zeros(3) if rvec is None else rvec).as_matrix()
        translation = -rotation @ np.asarray(center)
        return cv2.projectPoints(points, cv2.Rodrigues(rotation)[0], translation, calibration.matrix, np.array(calibration.distortion))[0].reshape(-1, 2)
    return calibration, points, project


def rendered_motion_frames(count=15):
    """Idealized projected 3D texture for state/flow integration, not a sensor model."""
    c = CameraCalibration(240, 180, 200., 200., 120., 90., (0., 0., 0., 0., 0.))
    rng = np.random.default_rng(11)
    points = rng.uniform([-2, -1.3, 3], [2, 1.3, 8], (180, 3))
    textures = rng.integers(50, 255, (180, 5, 5), dtype=np.uint8)
    images, truth = [], []
    for i in range(count):
        center = np.array([i * .12, .03 * np.sin(i * .3), 0.])
        pixels = cv2.projectPoints(points, np.zeros(3), -center, c.matrix, np.zeros(5))[0].reshape(-1, 2)
        image = np.zeros((180, 240), np.uint8)
        for j, (x, y) in enumerate(np.rint(pixels).astype(int)):
            if 3 < x < 237 and 3 < y < 177:
                image[y-2:y+3, x-2:x+3] = textures[j]
        pose = np.eye(4); pose[:3, 3] = center
        images.append(image); truth.append(pose)
    return c, images, PoseSeries(np.arange(count) * .025 + .0125, np.asarray(truth))


def validate_research(output_dir):
    cv2.setNumThreads(1); cv2.ocl.setUseOpenCL(False); cv2.setRNGSeed(7)
    c, points, project = validation_geometry()
    pose, mapped, mask, status = bootstrap_geometry(c, project([0, 0, 0]), project([.2, 0, 0]))
    cases = []
    cases.append({"case": "two_view_translation_direction", "status": status,
                  "passed": bool(pose is not None and mask.sum() >= 100 and np.dot(pose[:3, 3], [1, 0, 0]) > .99)})
    if pose is not None:
        second, inliers = pnp_geometry(c, mapped[mask], project([.4, 0, 0])[mask])
        # Bootstrap baseline .2 m becomes one arbitrary unit; .4 m must become
        # two units via PnP, without another unit-translation integration step.
        error = float(np.linalg.norm(second[:3, 3] - [2, 0, 0])) if second is not None else None
        cases.append({"case": "landmark_scale_preserved_by_pnp", "center_error_arbitrary_units": error,
                      "passed": error is not None and error < .02})
    pure, _, _, reason = bootstrap_geometry(c, project([0, 0, 0]), project([0, 0, 0], [.03, -.04, .01]))
    cases.append({"case": "pure_rotation_does_not_initialize_translation", "status": reason, "passed": pure is None})
    times = np.linspace(0, 2, 101)
    truth = np.tile(np.eye(4), (len(times), 1, 1))
    truth[:, :3, 3] = np.column_stack([times, .2 * times**2, .1 * np.sin(times)])
    q = Rotation.from_euler("xyz", [12, -4, 24], degrees=True).as_matrix()
    estimate = truth.copy()
    estimate[:, :3, :3] = q.T
    estimate[:, :3, 3] = ((q.T @ (truth[:, :3, 3] - [2, 3, -1]).T) / 3).T
    metrics, _ = evaluate_trajectory(PoseSeries(times, estimate), PoseSeries(times, truth))
    cases.append({"case": "known_global_sim3_zero_ate_and_rpe", "ate_rmse_m": metrics.get("ate_rmse_m"),
                  "rpe_translation_rmse_m": metrics.get("rpe_translation_rmse_m"),
                  "passed": metrics["status"] == "ok" and metrics["ate_rmse_m"] < 1e-8 and metrics["rpe_translation_rmse_m"] < 1e-8})
    camera, frames, truth_series = rendered_motion_frames()
    cv2.setRNGSeed(7)
    vo = VisualOdometry(camera)
    for time, frame in zip(truth_series.times, frames):
        vo.update(frame, float(time), float(time + .0125))
    if len(vo.poses) >= 10:
        estimated = PoseSeries(np.array([p["time_s"] for p in vo.poses]), np.array([p["T_world_camera"] for p in vo.poses]))
        motion_metrics, _ = evaluate_trajectory(estimated, truth_series)
        error = motion_metrics.get("ate_rmse_m")
    else:
        error = None
    cases.append({"case": "rendered_3d_flow_to_mapped_trajectory", "pose_samples": len(vo.poses), "ate_rmse_m": error,
                  "passed": error is not None and error < .1})
    report = {"schema_version": 1, "experiment": "known_geometry_and_trajectory_metrics", "seed": 23,
              "real_sensor_accuracy_measured": False, "environment": environment(), "cases": cases, "passed": all(c["passed"] for c in cases)}
    out = Path(output_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "validation.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return report
