"""Calibrated monocular VO: two-view bootstrap, mapped PnP, explicit segments.

No ground truth, per-step unit translations, IMU or metric scale enters estimation.
Every segment has its own arbitrary gauge; losses are never silently bridged.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from adaptive_event_vo.datasets.calibration import CameraCalibration
from .optical_flow import FlowConfig, estimate_flow


@dataclass(frozen=True)
class OdometryConfig:
    min_bootstrap_tracks: int = 20
    min_bootstrap_fraction: float = 0.5
    min_pnp_inliers: int = 12
    min_pnp_fraction: float = 0.4
    min_parallax_deg: float = 0.75
    reprojection_px: float = 2.0
    bootstrap_timeout_s: float = 1.0
    keyframe_period_s: float = 0.15
    max_landmarks: int = 300
    ransac_iterations: int = 150

    def __post_init__(self):
        for name in ("min_bootstrap_tracks", "min_pnp_inliers", "max_landmarks", "ransac_iterations"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 5:
                raise ValueError(f"{name} must be an integer >= 5")
        values = (self.min_bootstrap_fraction, self.min_pnp_fraction, self.min_parallax_deg, self.reprojection_px, self.bootstrap_timeout_s, self.keyframe_period_s)
        if not np.all(np.isfinite(values)) or min(values) <= 0 or self.min_pnp_fraction > 1 or self.min_bootstrap_fraction > 1 or self.min_parallax_deg >= 90 or self.max_landmarks < self.min_bootstrap_tracks:
            raise ValueError("invalid geometric thresholds")


def triangulate(calibration: CameraCalibration, a: np.ndarray, b: np.ndarray,
                pose_a: np.ndarray, pose_b: np.ndarray, config: OdometryConfig) -> tuple[np.ndarray, np.ndarray]:
    """Triangulate into world coordinates and gate depth, parallax and reprojection."""
    na, nb = calibration.normalize(a), calibration.normalize(b)
    pa, pb = np.linalg.inv(pose_a)[:3], np.linalg.inv(pose_b)[:3]
    homogeneous = cv2.triangulatePoints(pa, pb, na.T, nb.T).T
    valid = np.abs(homogeneous[:, 3]) > 1e-10
    points = np.full((len(a), 3), np.nan)
    points[valid] = homogeneous[valid, :3] / homogeneous[valid, 3:4]
    ca = (pa[:, :3] @ points.T).T + pa[:, 3]
    cb = (pb[:, :3] @ points.T).T + pb[:, 3]
    valid &= np.isfinite(points).all(axis=1) & (ca[:, 2] > 1e-5) & (cb[:, 2] > 1e-5)
    with np.errstate(invalid="ignore", divide="ignore"):
        ra, rb = points - pose_a[:3, 3], points - pose_b[:3, 3]
        angles = np.degrees(np.arccos(np.clip(np.sum(ra * rb, axis=1) / (np.linalg.norm(ra, axis=1) * np.linalg.norm(rb, axis=1)), -1, 1)))
        err_a = np.linalg.norm(ca[:, :2] / ca[:, 2:3] - na, axis=1)
        err_b = np.linalg.norm(cb[:, :2] / cb[:, 2:3] - nb, axis=1)
    threshold = config.reprojection_px / min(calibration.fx, calibration.fy)
    valid &= np.isfinite(angles) & (angles >= config.min_parallax_deg) & (err_a <= threshold) & (err_b <= threshold)
    return points, valid


def bootstrap_geometry(calibration: CameraCalibration, a: np.ndarray, b: np.ndarray,
                       config: OdometryConfig = OdometryConfig()) -> tuple[np.ndarray | None, np.ndarray, np.ndarray, str]:
    if len(a) < config.min_bootstrap_tracks:
        return None, np.empty((0, 3)), np.zeros(len(a), bool), "insufficient_bootstrap_tracks"
    na, nb = calibration.normalize(a), calibration.normalize(b)
    if np.median(np.linalg.norm(a - b, axis=1)) < 2:
        return None, np.empty((0, 3)), np.zeros(len(a), bool), "waiting_for_motion"
    essential, mask = cv2.findEssentialMat(na, nb, np.eye(3), method=cv2.RANSAC, prob=.999,
                                         threshold=config.reprojection_px / min(calibration.fx, calibration.fy))
    if essential is None:
        return None, np.empty((0, 3)), np.zeros(len(a), bool), "essential_failed"
    # Refine the minimal-sample RANSAC result on all its inliers. A five-point
    # solution inside a loose pixel threshold can otherwise choose the wrong
    # translation even for exact, distortion-corrected correspondences.
    inlier_ids = mask.ravel() > 0
    if inlier_ids.sum() >= 8:
        refined, _ = cv2.findFundamentalMat(na[inlier_ids], nb[inlier_ids], cv2.FM_8POINT)
        if refined is not None and refined.shape == (3, 3):
            u, _, vt = np.linalg.svd(refined)
            essential = u @ np.diag([1., 1., 0.]) @ vt
    best = None
    for candidate in essential.reshape(-1, 3, 3):
        recovered = cv2.recoverPose(candidate, na, nb, np.eye(3), distanceThresh=1e6, mask=mask.copy())
        count, rotation, translation, cheirality = recovered[:4]
        if best is None or count > best[0]:
            best = (count, rotation, translation, cheirality)
    _, rotation, translation, cheirality = best
    pose = np.eye(4)
    pose[:3, :3], pose[:3, 3] = rotation.T, (-rotation.T @ translation).ravel()
    points, geometric = triangulate(calibration, a, b, np.eye(4), pose, config)
    geometric &= cheirality.ravel() > 0
    if geometric.sum() < config.min_bootstrap_tracks or geometric.mean() < config.min_bootstrap_fraction:
        return None, points, geometric, "degenerate_or_low_parallax"
    return pose, points, geometric, "initialized"


def pnp_geometry(calibration: CameraCalibration, points: np.ndarray, pixels: np.ndarray,
                 config: OdometryConfig = OdometryConfig()) -> tuple[np.ndarray | None, np.ndarray]:
    valid = np.zeros(len(points), bool)
    if len(points) < config.min_pnp_inliers:
        return None, valid
    ok, rvec, tvec, inliers = cv2.solvePnPRansac(np.ascontiguousarray(points, dtype=float),
        np.ascontiguousarray(pixels, dtype=float), calibration.matrix, np.asarray(calibration.distortion),
        iterationsCount=config.ransac_iterations, reprojectionError=config.reprojection_px, confidence=.999, flags=cv2.SOLVEPNP_EPNP)
    if not ok or inliers is None or len(inliers) < config.min_pnp_inliers or len(inliers) / len(points) < config.min_pnp_fraction:
        return None, valid
    indices = inliers.ravel()
    rvec, tvec = cv2.solvePnPRefineLM(points[indices], pixels[indices], calibration.matrix, np.asarray(calibration.distortion), rvec, tvec)
    rotation = cv2.Rodrigues(rvec)[0]
    projected = cv2.projectPoints(points, rvec, tvec, calibration.matrix, np.asarray(calibration.distortion))[0].reshape(-1, 2)
    depth = ((rotation @ points.T).T + tvec.ravel())[:, 2]
    valid[indices] = True
    valid &= (depth > 1e-5) & (np.linalg.norm(projected - pixels, axis=1) <= config.reprojection_px)
    if valid.sum() < config.min_pnp_inliers:
        return None, valid
    pose = np.eye(4)
    pose[:3, :3], pose[:3, 3] = rotation.T, (-rotation.T @ tvec).ravel()
    return pose, valid


class VisualOdometry:
    def __init__(self, calibration: CameraCalibration, flow: FlowConfig = FlowConfig(), config: OdometryConfig = OdometryConfig()):
        self.calibration, self.flow, self.config = calibration, flow, config
        self.segment, self.poses = 0, []
        self.previous_image, self.previous_time = None, None
        self.pose = None
        self.points, self.pixels = np.empty((0, 3)), np.empty((0, 2))

    def _features(self, image):
        found = cv2.goodFeaturesToTrack(image, self.flow.max_corners, self.flow.quality_level,
                                      self.flow.min_distance_px, blockSize=self.flow.block_size)
        return found.reshape(-1, 2) if found is not None else np.empty((0, 2), dtype=np.float32)

    def _anchor(self, image, time):
        self.anchor_time, self.anchor_pixels = time, self._features(image)
        self.pixels = self.anchor_pixels.copy()
        self.pose = None
        self.points = np.empty((0, 3))

    def _record(self, time, pose, available_s):
        self.poses.append({"time_s": float(time), "available_s": float(available_s), "segment": self.segment, "T_world_camera": pose.tolist()})

    def update(self, image: np.ndarray, time_s: float, available_s: float) -> dict:
        if image.shape != (self.calibration.height, self.calibration.width) or image.dtype != np.uint8:
            raise ValueError("VO image does not match calibrated sensor")
        if not np.isfinite(time_s) or not np.isfinite(available_s) or available_s < time_s or (self.previous_time is not None and time_s <= self.previous_time):
            raise ValueError("VO needs increasing finite reference times and nonretroactive availability")
        if self.previous_image is None:
            self._anchor(image, time_s)
            self.previous_image, self.previous_time = image, time_s
            return {"status": "bootstrap_anchor", "segment": self.segment, "map_points": 0, "pose_valid": False}
        tracked = estimate_flow(self.previous_image, image, dt_s=time_s - self.previous_time,
                                config=self.flow, points_xy=self.pixels)
        mask = tracked.valid
        if self.pose is None:
            self.anchor_pixels = self.anchor_pixels[mask] if len(mask) else np.empty((0, 2))
            self.pixels = tracked.target_xy[mask]
            pose, points, geometric, status = bootstrap_geometry(self.calibration, self.anchor_pixels, self.pixels, self.config)
            if pose is not None:
                self.points, self.pixels, self.pose = points[geometric], self.pixels[geometric], pose
                self._record(self.anchor_time, np.eye(4), available_s)
                self._record(time_s, pose, available_s)
                self.key_image, self.key_time, self.key_pose = image, time_s, pose.copy()
            elif len(self.pixels) < self.config.min_bootstrap_tracks or time_s - self.anchor_time > self.config.bootstrap_timeout_s:
                self._anchor(image, time_s)
                status = "bootstrap_reset:" + status
        else:
            self.points, self.pixels = self.points[mask] if len(mask) else np.empty((0, 3)), tracked.target_xy[mask]
            pose, inliers = pnp_geometry(self.calibration, self.points, self.pixels, self.config)
            if pose is None:
                self.segment += 1
                self._anchor(image, time_s)
                status = "tracking_lost"
            else:
                self.points, self.pixels, self.pose = self.points[inliers], self.pixels[inliers], pose
                self._record(time_s, pose, available_s)
                status = "tracked"
                if time_s - self.key_time >= self.config.keyframe_period_s:
                    if len(self.points) < self.config.max_landmarks:
                        extra = estimate_flow(self.key_image, image, dt_s=time_s - self.key_time, config=self.flow)
                        a, b = extra.source_xy[extra.valid], extra.target_xy[extra.valid]
                        if len(a):
                            new_points, usable = triangulate(self.calibration, a, b, self.key_pose, pose, self.config)
                            if len(self.pixels):
                                usable &= np.min(np.linalg.norm(b[:, None] - self.pixels[None], axis=2), axis=1) >= self.flow.min_distance_px
                            ids = np.flatnonzero(usable)[:self.config.max_landmarks - len(self.points)]
                            self.points, self.pixels = np.vstack([self.points, new_points[ids]]), np.vstack([self.pixels, b[ids]])
                    self.key_image, self.key_time, self.key_pose = image, time_s, pose.copy()
        self.previous_image, self.previous_time = image, time_s
        return {"status": status, "segment": self.segment, "map_points": len(self.points), "pose_valid": self.pose is not None}
