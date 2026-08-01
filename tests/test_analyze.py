import pytest

from braid_opto_power_measure.analyze import compute_centroids, validate_square_geometry, count_geometry_warnings

import pandas as pd


def test_compute_centroids_averages_four_led_positions():
    positions = pd.DataFrame([
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 1, "x": 0.000, "y": 0.000, "z": 0.100},
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 2, "x": 0.100, "y": 0.000, "z": 0.100},
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 3, "x": 0.100, "y": 0.100, "z": 0.100},
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 4, "x": 0.000, "y": 0.100, "z": 0.100},
    ])
    centroids = compute_centroids(positions, expected_count=4)
    assert len(centroids) == 1
    row = centroids.iloc[0]
    assert row["x_mm"] == pytest.approx(50.0)
    assert row["y_mm"] == pytest.approx(50.0)
    assert row["z_mm"] == pytest.approx(100.0)


def test_compute_centroids_skips_frames_with_wrong_object_count():
    positions = pd.DataFrame([
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 1, "x": 0.0, "y": 0.0, "z": 0.0},
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 2, "x": 0.1, "y": 0.0, "z": 0.0},
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 3, "x": 0.1, "y": 0.1, "z": 0.0},
    ])
    centroids = compute_centroids(positions, expected_count=4)
    assert len(centroids) == 0


def test_validate_square_geometry_accepts_perfect_square():
    points = [(0, 0, 0), (100, 0, 0), (100, 100, 0), (0, 100, 0)]
    assert validate_square_geometry(points, square_side_mm=100.0) is True


def test_validate_square_geometry_rejects_distorted_shape():
    points = [(0, 0, 0), (100, 0, 0), (100, 100, 0), (0, 300, 0)]
    assert validate_square_geometry(points, square_side_mm=100.0) is False


def test_count_geometry_warnings_counts_distorted_frames():
    positions = pd.DataFrame([
        # frame 1: perfect square (mm converted from meters: 0.1m = 100mm)
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 1, "x": 0.000, "y": 0.000, "z": 0.0},
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 2, "x": 0.100, "y": 0.000, "z": 0.0},
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 3, "x": 0.100, "y": 0.100, "z": 0.0},
        {"frame": 1, "trigger_timestamp": 10.0, "obj_id": 4, "x": 0.000, "y": 0.100, "z": 0.0},
        # frame 2: distorted
        {"frame": 2, "trigger_timestamp": 11.0, "obj_id": 1, "x": 0.000, "y": 0.000, "z": 0.0},
        {"frame": 2, "trigger_timestamp": 11.0, "obj_id": 2, "x": 0.100, "y": 0.000, "z": 0.0},
        {"frame": 2, "trigger_timestamp": 11.0, "obj_id": 3, "x": 0.100, "y": 0.100, "z": 0.0},
        {"frame": 2, "trigger_timestamp": 11.0, "obj_id": 4, "x": 0.000, "y": 0.300, "z": 0.0},
    ])
    assert count_geometry_warnings(positions, square_side_mm=100.0) == 1
