import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from adaptive_event_vo.datasets.ground_truth import PoseSeries
from adaptive_event_vo.evaluation.trajectory_metrics import align_sim3, evaluate_trajectory


def poses(times, positions, rotations=None):
    matrices = np.tile(np.eye(4), (len(times), 1, 1))
    matrices[:, :3, 3] = positions
    if rotations is not None: matrices[:, :3, :3] = rotations
    return PoseSeries(np.asarray(times), matrices)


class TrajectoryTests(unittest.TestCase):
    def test_known_sim3_recovered_without_reflection(self):
        rng = np.random.default_rng(9); x = rng.normal(size=(50, 3))
        q = Rotation.from_euler("xyz", [20, -15, 4], degrees=True).as_matrix()
        y = (3 * q @ x.T).T + [2, 4, -1]
        aligned, fit = align_sim3(x, y)
        np.testing.assert_allclose(aligned, y, atol=1e-12)
        self.assertAlmostEqual(fit["scale"], 3)
        self.assertAlmostEqual(np.linalg.det(fit["rotation"]), 1)
        reflected = x * [-1, 1, 1]
        reflected_fit, _ = align_sim3(x, reflected)
        self.assertGreater(np.linalg.norm(reflected_fit - reflected), 1)

    def test_association_slerp_boundaries_gaps_and_no_extrapolation(self):
        r = Rotation.from_euler("z", np.array([0, 90, 180])[:, None], degrees=True).as_matrix()
        p = poses([0, 1, 3], [[0, 0, 0], [1, 0, 0], [3, 0, 0]], r)
        sampled, valid = p.sample(np.array([-.1, 0, .5, 2, 3, 3.1]), max_gap_s=1.1)
        self.assertEqual(valid.tolist(), [False, True, True, False, True, False])
        self.assertAlmostEqual(sampled[2, 0, 3], .5)
        np.testing.assert_allclose(sampled[2, :3, :3], Rotation.from_euler("z", 45, degrees=True).as_matrix(), atol=1e-12)

    def test_constant_time_lag_and_known_translation_rpe(self):
        times = np.arange(0, 2.001, .02)
        xyz = np.column_stack([times, .1 * times**2, .02 * times**3])
        truth = poses(times, xyz)
        est = poses(times, xyz)
        report, _ = evaluate_trajectory(est, truth, rpe_lag_s=.2)
        self.assertAlmostEqual(report["ate_rmse_m"], 0, places=10)
        self.assertAlmostEqual(report["rpe_translation_rmse_m"], 0, places=10)
        self.assertEqual(report["rpe_pairs"], 91)
        # Change only orientation by a known time-varying yaw. ATE remains zero;
        # each 0.2 s relative rotation has exactly 2 degrees of error.
        rot = Rotation.from_euler("z", (times * 10)[:, None], degrees=True).as_matrix()
        report, _ = evaluate_trajectory(poses(times, xyz, rot), truth)
        self.assertAlmostEqual(report["rpe_rotation_rmse_deg"], 2, places=6)

    def test_stationary_scale_and_missing_ground_truth_are_not_fabricated(self):
        t = np.arange(5) * .02
        stationary = poses(t, np.zeros((5, 3)))
        report, _ = evaluate_trajectory(stationary, stationary)
        self.assertEqual(report["status"], "alignment_unobservable")
        other = poses(t + 10, np.column_stack([t, t * 0, t * 0]))
        report, _ = evaluate_trajectory(stationary, other)
        self.assertEqual(report["status"], "insufficient_ground_truth_matches")

    def test_invalid_pose_conventions_are_rejected(self):
        for text in ("0 0 0 0 0 0 0 0", "0 0 0 0 0 0 0 1\n0 1 0 0 0 0 0 1", "nan 0 0 0 0 0 0 1"):
            with self.subTest(text=text), self.assertRaises(ValueError): PoseSeries.from_text(text)
