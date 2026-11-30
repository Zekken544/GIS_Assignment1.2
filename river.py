"""Identify open water and measure its contiguous width on one fixed transect."""
from dataclasses import dataclass
from datetime import date

import numpy as np
from scipy import ndimage

from copernicus import RESOLUTION, SIZE

NDWI_THRESHOLD = 0.08
SAMPLE_M = 2.0
PIN_SEARCH_M = 120
HALF_TRANSECT_M = 400
MIN_CLEAR_DATES = 3


@dataclass
class Scene:
    day: date
    rgb: np.ndarray
    water: np.ndarray
    valid: np.ndarray

    @classmethod
    def from_bands(cls, day, bands):
        red, green, blue, nir, scl, available = bands
        denominator = green + nir
        ndwi = np.divide(green - nir, denominator, out=np.zeros_like(green), where=denominator > 0)
        valid = ((available == 1) & np.isin(scl, [2, 4, 5, 6, 7])
                 & np.all(np.isfinite(bands), axis=0))
        water = valid & ((ndwi >= NDWI_THRESHOLD) | (scl == 6))
        rgb = np.nan_to_num(np.stack([red, green, blue], axis=-1))
        rgb = np.uint8(np.clip(rgb * 3.2, 0, 1) * 255)
        return cls(day, rgb, water, valid)


@dataclass(frozen=True)
class Transect:
    center: np.ndarray
    normal: np.ndarray

    def samples(self):
        distance = np.arange(-HALF_TRANSECT_M, HALF_TRANSECT_M + SAMPLE_M, SAMPLE_M)
        xy = self.center + distance[:, None] * self.normal / RESOLUTION
        rows, columns = np.floor(xy[:, ::-1] + 0.5).astype(int).T
        inside = (rows >= 0) & (rows < SIZE) & (columns >= 0) & (columns < SIZE)
        return distance[inside], xy[inside], rows[inside], columns[inside]


@dataclass
class Measurement:
    scene: Scene
    meters: float
    start: np.ndarray
    end: np.ndarray


def locate_transect(scenes):
    if not scenes:
        raise ValueError("No seasonal images were returned for this location.")
    center = np.full(2, (SIZE - 1) / 2)
    yy, xx = np.indices((SIZE, SIZE))
    near = np.hypot(xx - center[0], yy - center[1]) <= PIN_SEARCH_M / RESOLUTION
    water_count = np.sum([scene.water for scene in scenes], axis=0)
    valid_count = np.sum([scene.valid for scene in scenes], axis=0)
    persistent = (water_count >= 2) & (2 * water_count >= valid_count)
    labels, _ = ndimage.label(persistent, structure=np.ones((3, 3)))
    options = np.column_stack(np.nonzero(near & persistent))[:, ::-1]
    if not len(options):
        raise ValueError("No consistently visible water within 120 m of the pin.")
    for anchor in sorted(options, key=lambda point: np.linalg.norm(point - center)):
        x, y = anchor
        component = labels == labels[y, x]
        nearby = component & (np.hypot(xx - x, yy - y) <= 24)
        points = np.column_stack(np.nonzero(nearby))[:, ::-1]
        if len(points) < 25:
            continue
        values, vectors = np.linalg.eigh(np.cov(points.T))
        if values[-1] < max(2 * values[0], 10):
            continue
        tangent = vectors[:, -1]
        normal = np.array([-tangent[1], tangent[0]])
        line = Transect(anchor.astype(float), normal)
        distances, _, rows, cols = line.samples()
        connected = component[rows, cols]
        zeros = np.flatnonzero(~connected)
        negative = zeros[distances[zeros] < 0]
        positive = zeros[distances[zeros] > 0]
        if not len(negative) or not len(positive):
            continue
        # Move the pin to the midpoint of the same connected channel.
        offset = (distances[negative[-1]] + distances[positive[0]]) / 2
        return Transect(line.center + offset * normal / RESOLUTION, normal)
    raise ValueError("The nearby water does not have a clear channel direction. Try a straighter reach.")


def measure(scene, line):
    distances, xy, rows, columns = line.samples()
    water = scene.water[rows, columns]
    valid = scene.valid[rows, columns]
    middle = int(np.argmin(abs(distances)))
    # Require the reference center to stay wet to avoid measuring a neighboring channel.
    if not water[middle]:
        return None
    left = right = middle
    while left > 0 and water[left - 1]:
        left -= 1
    while right < len(water) - 1 and water[right + 1]:
        right += 1
    # Both edges must meet observed land, not a cloud or the edge of the image.
    if left == 0 or right + 1 == len(water) or not (valid[left - 1] and valid[right + 1]):
        return None
    length = distances[right] - distances[left] + SAMPLE_M
    if length < 2 * RESOLUTION:
        return None
    return Measurement(scene, length, (xy[left - 1] + xy[left]) / 2,
                       (xy[right] + xy[right + 1]) / 2)


def summarize(measurements, months):
    seasonal = [result for result in measurements if result.scene.day.month in months]
    if len(seasonal) < MIN_CLEAR_DATES:
        raise ValueError(f"Only {len(seasonal)} usable seasonal widths. At least three are needed.")
    median = float(np.median([result.meters for result in seasonal]))
    typical = min(seasonal, key=lambda result: abs(result.meters - median))
    widest = max(seasonal, key=lambda result: (result.meters, result.scene.day))
    latest = max(measurements, key=lambda result: result.scene.day)
    return median, typical, widest, latest
