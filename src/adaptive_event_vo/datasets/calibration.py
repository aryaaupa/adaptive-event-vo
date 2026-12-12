"""Validated DAVIS calibration for distorted pixels and normalized bearings."""

from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class CameraCalibration:
    width: int
    height: int
    fx: float
    fy: float
    cx: float
    cy: float
    distortion: tuple[float, float, float, float, float]

    @classmethod
    def from_davis_text(cls, text: str, *, width: int, height: int) -> "CameraCalibration":
        values = np.asarray([float(v) for v in text.split()])
        if values.shape != (9,) or not np.all(np.isfinite(values)):
            raise ValueError("DAVIS calibration requires nine finite values: fx fy cx cy k1 k2 p1 p2 k3")
        if width <= 0 or height <= 0 or values[0] <= 0 or values[1] <= 0:
            raise ValueError("sensor size and focal lengths must be positive")
        if not (0 <= values[2] < width and 0 <= values[3] < height):
            raise ValueError("calibration principal point lies outside the sensor")
        return cls(width, height, *map(float, values[:4]), tuple(map(float, values[4:])))

    def to_dict(self) -> dict:
        return {**asdict(self), "model": "pinhole_radtan", "distortion_order": ["k1", "k2", "p1", "p2", "k3"]}

    @classmethod
    def from_dict(cls, data: dict) -> "CameraCalibration":
        text = " ".join(str(x) for x in [data[k] for k in ("fx", "fy", "cx", "cy")] + list(data["distortion"]))
        return cls.from_davis_text(text, width=data["width"], height=data["height"])

    @property
    def matrix(self) -> np.ndarray:
        return np.array([[self.fx, 0, self.cx], [0, self.fy, self.cy], [0, 0, 1]], dtype=float)

    def normalize(self, points: np.ndarray) -> np.ndarray:
        import cv2
        points = np.asarray(points, dtype=float).reshape(-1, 1, 2)
        if not np.all(np.isfinite(points)):
            raise ValueError("pixel coordinates must be finite")
        if not len(points):
            return np.empty((0, 2))
        return cv2.undistortPoints(points, self.matrix, np.asarray(self.distortion)).reshape(-1, 2)
