import contextlib
import io
import tempfile
import unittest

import cv2
import numpy as np

from adaptive_event_vo.cli import main
from adaptive_event_vo.evaluation.research_validation import rendered_motion_frames, validation_geometry, validate_research
from adaptive_event_vo.motion.odometry import VisualOdometry, bootstrap_geometry, pnp_geometry


class OdometryTests(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1); cv2.setRNGSeed(7)

    def test_distortion_correction_and_pnp_preserve_bootstrap_scale(self):
        c, points, project = validation_geometry()
        normalized = c.normalize(project([0, 0, 0]))
        np.testing.assert_allclose(normalized, points[:, :2] / points[:, 2:], atol=2e-7)
        pose, mapped, valid, status = bootstrap_geometry(c, project([0, 0, 0]), project([.2, 0, 0]))
        self.assertEqual(status, "initialized"); self.assertGreater(valid.sum(), 100)
        np.testing.assert_allclose(pose[:3, 3], [1, 0, 0], atol=.01)
        later, inliers = pnp_geometry(c, mapped[valid], project([.4, 0, 0])[valid])
        self.assertGreater(inliers.sum(), 100)
        np.testing.assert_allclose(later[:3, 3], [2, 0, 0], atol=.02)

    def test_rotation_only_and_too_few_correspondences_fail(self):
        c, _, p = validation_geometry()
        self.assertIsNone(bootstrap_geometry(c, p([0, 0, 0]), p([0, 0, 0], [.03, -.04, .01]))[0])
        self.assertIsNone(bootstrap_geometry(c, p([0, 0, 0])[:4], p([.2, 0, 0])[:4])[0])
        self.assertIsNone(pnp_geometry(c, np.zeros((3, 3)), np.zeros((3, 2)))[0])

    def test_corrupted_correspondences_cannot_initialize_on_a_small_geometric_subset(self):
        c, _, project = validation_geometry()
        a, b = project([0, 0, 0]), project([.2, 0, 0])
        rng = np.random.default_rng(13)
        b[:35] = rng.uniform([0, 0], [240, 180], (35, 2))
        pose, _, _, _ = bootstrap_geometry(c, a, b)
        self.assertTrue(pose is None or np.dot(pose[:3, 3], [1, 0, 0]) > .99)

    def test_blank_stream_never_creates_identity_trajectory(self):
        c, _, _ = validation_geometry()
        vo = VisualOdometry(c)
        for i in range(20): vo.update(np.zeros((180, 240), np.uint8), .01 + i * .025, .025 + i * .025)
        self.assertEqual(vo.poses, [])

    def test_validation_command(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["validate-research", "--output-dir", directory]), 0)
            self.assertTrue(validate_research(directory)["passed"])

    def test_rendered_motion_and_loss_start_independent_gauges(self):
        c, images, truth = rendered_motion_frames()
        vo = VisualOdometry(c)
        for t, image in zip(truth.times, images): vo.update(image, float(t), float(t + .0125))
        self.assertGreaterEqual(len(vo.poses), 10)
        before = len(vo.poses)
        result = vo.update(np.zeros_like(images[-1]), .4, .4125)
        self.assertEqual(result["status"], "tracking_lost")
        self.assertEqual(len(vo.poses), before)
        for t, image in zip(truth.times + .5, images): vo.update(image, float(t), float(t + .0125))
        self.assertEqual({p["segment"] for p in vo.poses}, {0, 1})
        origin = next(p for p in vo.poses if p["segment"] == 1)
        np.testing.assert_allclose(origin["T_world_camera"], np.eye(4))
        self.assertGreater(origin["available_s"], origin["time_s"])
