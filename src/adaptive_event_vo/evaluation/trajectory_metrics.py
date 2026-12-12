"""Single-segment Sim(3) ATE and fixed-time-lag RPE in metres/degrees."""

import numpy as np

from adaptive_event_vo.datasets.ground_truth import PoseSeries


def align_sim3(estimated: np.ndarray, reference: np.ndarray) -> tuple[np.ndarray, dict]:
    x, y = np.asarray(estimated, dtype=float), np.asarray(reference, dtype=float)
    if x.shape != y.shape or x.ndim != 2 or x.shape[1] != 3 or len(x) < 3 or not np.all(np.isfinite([x, y])):
        raise ValueError("alignment needs at least three finite matched 3D positions")
    xc, yc = x - x.mean(axis=0), y - y.mean(axis=0)
    variance = np.mean(np.sum(xc * xc, axis=1))
    if variance < 1e-12 or np.mean(np.sum(yc * yc, axis=1)) < 1e-12:
        raise ValueError("Sim(3) scale is undefined for a stationary trajectory")
    u, singular, vt = np.linalg.svd(yc.T @ xc / len(x))
    sign = np.ones(3)
    sign[-1] = np.sign(np.linalg.det(u @ vt))
    rotation = u @ np.diag(sign) @ vt
    scale = float((singular * sign).sum() / variance)
    if scale <= 0:
        raise ValueError("nonpositive alignment scale")
    translation = y.mean(axis=0) - scale * rotation @ x.mean(axis=0)
    aligned = (scale * rotation @ x.T).T + translation
    return aligned, {"scale": scale, "rotation": rotation.tolist(), "translation": translation.tolist(),
                     "position_rank": int(np.linalg.matrix_rank(xc)), "type": "one Sim(3) per primary segment"}


def evaluate_trajectory(estimated: PoseSeries, ground_truth: PoseSeries, *, gt_max_gap_s: float = .05,
                        pose_max_gap_s: float = .1, rpe_lag_s: float = .2, rpe_grid_s: float = .02) -> tuple[dict, dict]:
    if any(not np.isfinite(v) or v <= 0 for v in (gt_max_gap_s, pose_max_gap_s, rpe_lag_s, rpe_grid_s)):
        raise ValueError("association gaps, RPE lag and grid must be positive")
    reference, valid = ground_truth.sample(estimated.times, gt_max_gap_s)
    if valid.sum() < 3:
        return {"status": "insufficient_ground_truth_matches", "matched_poses": int(valid.sum())}, {}
    try:
        aligned_xyz, alignment = align_sim3(estimated.poses[valid, :3, 3], reference[valid, :3, 3])
    except ValueError as exc:
        return {"status": "alignment_unobservable", "reason": str(exc), "matched_poses": int(valid.sum())}, {}
    errors = np.linalg.norm(aligned_xyz - reference[valid, :3, 3], axis=1)
    aligned_poses = estimated.poses.copy()
    rotation = np.asarray(alignment["rotation"])
    aligned_poses[:, :3, :3] = rotation @ estimated.poses[:, :3, :3]
    aligned_poses[:, :3, 3] = (alignment["scale"] * rotation @ estimated.poses[:, :3, 3].T).T + alignment["translation"]
    aligned_series = PoseSeries(estimated.times, aligned_poses)
    start = np.ceil(estimated.times[0] / rpe_grid_s) * rpe_grid_s
    grid = np.arange(start, estimated.times[-1] - rpe_lag_s + 1e-12, rpe_grid_s)
    first, av = aligned_series.sample(grid, pose_max_gap_s)
    second, bv = aligned_series.sample(grid + rpe_lag_s, pose_max_gap_s)
    ga, gv = ground_truth.sample(grid, gt_max_gap_s)
    gb, hv = ground_truth.sample(grid + rpe_lag_s, gt_max_gap_s)
    paired = av & bv & gv & hv
    translation_errors, rotation_errors = [], []
    for i in np.flatnonzero(paired):
        delta_est = np.linalg.inv(first[i]) @ second[i]
        delta_gt = np.linalg.inv(ga[i]) @ gb[i]
        residual = np.linalg.inv(delta_gt) @ delta_est
        translation_errors.append(float(np.linalg.norm(residual[:3, 3])))
        rotation_errors.append(float(np.degrees(np.arccos(np.clip((np.trace(residual[:3, :3]) - 1) / 2, -1, 1)))))
    rmse = lambda values: float(np.sqrt(np.mean(np.square(values)))) if len(values) else None
    metrics = {"status": "ok", "matched_poses": int(valid.sum()), "unmatched_poses": int((~valid).sum()),
               "ate_rmse_m": rmse(errors), "alignment": alignment, "rpe_lag_s": rpe_lag_s,
               "rpe_grid_s": rpe_grid_s, "rpe_pairs": len(translation_errors), "rpe_candidate_pairs": len(grid),
               "rpe_translation_rmse_m": rmse(translation_errors), "rpe_rotation_rmse_deg": rmse(rotation_errors),
               "gt_max_gap_s": gt_max_gap_s, "pose_max_gap_s": pose_max_gap_s}
    detail = {"times": estimated.times[valid].tolist(), "estimated_xyz": aligned_xyz.tolist(),
              "ground_truth_xyz": reference[valid, :3, 3].tolist(), "position_error_m": errors.tolist()}
    return metrics, detail
