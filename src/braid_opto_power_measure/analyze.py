"""Offline alignment and heatmap generation for braid + power-meter recordings."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Iterator

import pandas as pd

from .units import dbm_to_watts, power_to_irradiance_uw_per_mm2


def frame_groups_with_n_objects(
    positions: pd.DataFrame, expected_count: int
) -> Iterator[tuple[int, float, list[tuple[float, float, float]]]]:
    """Yield (frame, trigger_timestamp, points_mm) for frames with exactly expected_count distinct obj_ids."""
    for frame, group in positions.groupby("frame"):
        if group["obj_id"].nunique() != expected_count:
            continue
        points_mm = list(zip(group["x"] * 1000, group["y"] * 1000, group["z"] * 1000))
        yield frame, group["trigger_timestamp"].iloc[0], points_mm


def compute_centroids(positions: pd.DataFrame, expected_count: int = 4) -> pd.DataFrame:
    rows = []
    for frame, trigger_timestamp, points_mm in frame_groups_with_n_objects(positions, expected_count):
        xs, ys, zs = zip(*points_mm)
        rows.append({
            "frame": frame,
            "trigger_timestamp": trigger_timestamp,
            "x_mm": sum(xs) / len(xs),
            "y_mm": sum(ys) / len(ys),
            "z_mm": sum(zs) / len(zs),
        })
    return pd.DataFrame(rows, columns=["frame", "trigger_timestamp", "x_mm", "y_mm", "z_mm"])


def validate_square_geometry(
    points_mm: list[tuple[float, float, float]], square_side_mm: float, tolerance_frac: float = 0.1
) -> bool:
    """Check that 4 points roughly form a square of the given side length (order-independent)."""
    if len(points_mm) != 4:
        raise ValueError("validate_square_geometry expects exactly 4 points")
    distances = []
    for i in range(4):
        for j in range(i + 1, 4):
            dx = points_mm[i][0] - points_mm[j][0]
            dy = points_mm[i][1] - points_mm[j][1]
            dz = points_mm[i][2] - points_mm[j][2]
            distances.append(math.sqrt(dx * dx + dy * dy + dz * dz))
    distances.sort()
    sides, diagonals = distances[:4], distances[4:]
    expected_diagonal = square_side_mm * math.sqrt(2)
    side_ok = all(abs(d - square_side_mm) <= tolerance_frac * square_side_mm for d in sides)
    diagonal_ok = all(abs(d - expected_diagonal) <= tolerance_frac * expected_diagonal for d in diagonals)
    return side_ok and diagonal_ok


def count_geometry_warnings(
    positions: pd.DataFrame, square_side_mm: float, expected_count: int = 4, tolerance_frac: float = 0.1
) -> int:
    warnings = 0
    for _frame, _ts, points_mm in frame_groups_with_n_objects(positions, expected_count):
        if not validate_square_geometry(points_mm, square_side_mm, tolerance_frac):
            warnings += 1
    return warnings


def load_power(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    df["power_w"] = df.apply(
        lambda row: row["power"] if row["power_units"] == "W" else dbm_to_watts(row["power"]),
        axis=1,
    )
    return df


def align_positions_and_power(
    centroids: pd.DataFrame, power: pd.DataFrame, tolerance_s: float = 0.02
) -> pd.DataFrame:
    centroids_sorted = centroids.sort_values("trigger_timestamp")
    power_sorted = power.sort_values("wall_clock_ts")
    merged = pd.merge_asof(
        centroids_sorted,
        power_sorted,
        left_on="trigger_timestamp",
        right_on="wall_clock_ts",
        direction="nearest",
        tolerance=tolerance_s,
    )
    return merged.dropna(subset=["power_w"])


def add_irradiance(aligned: pd.DataFrame, sensor_diameter_mm: float) -> pd.DataFrame:
    aligned = aligned.copy()
    aligned["irradiance_uw_mm2"] = aligned["power_w"].apply(
        lambda p: power_to_irradiance_uw_per_mm2(p, sensor_diameter_mm)
    )
    return aligned
