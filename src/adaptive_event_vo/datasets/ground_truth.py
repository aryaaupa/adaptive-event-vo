"""TUM-style camera-to-world poses with explicit association and no extrapolation."""

from dataclasses import dataclass
import io
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation, Slerp


@dataclass(frozen=True)
class PoseSeries:
    times: np.ndarray
    poses: np.ndarray

    def __post_init__(self):
        times, poses = np.asarray(self.times, dtype=float), np.asarray(self.poses, dtype=float)
        if times.ndim != 1 or poses.shape != (len(times), 4, 4) or not len(times):
            raise ValueError("pose series requires N times and N homogeneous matrices")
        if not np.all(np.isfinite(times)) or not np.all(np.isfinite(poses)) or np.any(np.diff(times) <= 0):
            raise ValueError("poses must be finite with strictly increasing times")
        if not np.allclose(poses[:, 3], [0, 0, 0, 1]) or not np.allclose(poses[:, :3, :3].transpose(0, 2, 1) @ poses[:, :3, :3], np.eye(3), atol=1e-6) or not np.allclose(np.linalg.det(poses[:, :3, :3]), 1, atol=1e-6):
            raise ValueError("poses require proper orthonormal rotations")
        object.__setattr__(self, "times", times.copy())
        object.__setattr__(self, "poses", poses.copy())

    @classmethod
    def from_text(cls, text: str) -> "PoseSeries":
        rows = np.loadtxt(io.StringIO(text), comments="#", ndmin=2)
        if rows.shape[1] != 8 or not np.all(np.isfinite(rows)):
            raise ValueError("ground truth must use t px py pz qx qy qz qw")
        quaternions = rows[:, 4:]
        if np.any(np.linalg.norm(quaternions, axis=1) < 1e-8):
            raise ValueError("zero ground-truth quaternion")
        matrices = np.tile(np.eye(4), (len(rows), 1, 1))
        matrices[:, :3, :3] = Rotation.from_quat(quaternions).as_matrix()
        matrices[:, :3, 3] = rows[:, 1:4]
        return cls(rows[:, 0], matrices)

    @classmethod
    def load(cls, path: str | Path) -> "PoseSeries":
        return cls.from_text(Path(path).read_text())

    def sample(self, queries: np.ndarray, max_gap_s: float = .05) -> tuple[np.ndarray, np.ndarray]:
        """Interpolate position/SLERP rotation only inside supported time gaps."""
        queries = np.asarray(queries, dtype=float)
        if queries.ndim != 1 or not np.all(np.isfinite(queries)) or not np.isfinite(max_gap_s) or max_gap_s <= 0:
            raise ValueError("queries must be finite and max_gap_s positive")
        result = np.tile(np.eye(4), (len(queries), 1, 1))
        valid = (queries >= self.times[0]) & (queries <= self.times[-1])
        right = np.searchsorted(self.times, queries, side="left")
        exact = valid & (self.times[np.minimum(right, len(self.times) - 1)] == queries)
        result[exact] = self.poses[right[exact]]
        interior = np.flatnonzero(valid & ~exact)
        for i in interior:
            lo, hi = right[i] - 1, right[i]
            gap = self.times[hi] - self.times[lo]
            if gap > max_gap_s:
                valid[i] = False
                continue
            weight = (queries[i] - self.times[lo]) / gap
            result[i, :3, 3] = (1 - weight) * self.poses[lo, :3, 3] + weight * self.poses[hi, :3, 3]
            result[i, :3, :3] = Slerp(self.times[[lo, hi]], Rotation.from_matrix(self.poses[[lo, hi], :3, :3]))([queries[i]]).as_matrix()[0]
        return result, valid
