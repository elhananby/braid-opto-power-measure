import pytest

from braid_opto_power_measure.analyze import compute_centroids, validate_square_geometry, count_geometry_warnings, align_positions_and_power, add_irradiance, load_power

import pandas as pd
import math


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


def test_load_power_adds_watts_column_and_keeps_light_on(tmp_path):
    csv_path = tmp_path / "power.csv"
    csv_path.write_text(
        "wall_clock_ts,power,power_units,light_on\n"
        "10.0,0.001,W,1\n"
        "10.1,0.0,dBm,0\n"
    )
    power = load_power(csv_path)
    assert power["power_w"].iloc[0] == pytest.approx(0.001)
    assert power["power_w"].iloc[1] == pytest.approx(0.001)  # 0 dBm == 1 mW
    assert list(power["light_on"]) == [1, 0]


def test_align_positions_and_power_matches_nearest_within_tolerance():
    centroids = pd.DataFrame([
        {"frame": 1, "trigger_timestamp": 10.000, "x_mm": 0, "y_mm": 0, "z_mm": 0},
        {"frame": 2, "trigger_timestamp": 10.100, "x_mm": 1, "y_mm": 1, "z_mm": 0},
    ])
    power = pd.DataFrame([
        {"wall_clock_ts": 10.005, "power_w": 0.001, "light_on": 1},
        {"wall_clock_ts": 10.500, "power_w": 0.002, "light_on": 0},
    ])
    aligned = align_positions_and_power(centroids, power, tolerance_s=0.02)
    assert len(aligned) == 1
    assert aligned.iloc[0]["frame"] == 1
    assert aligned.iloc[0]["power_w"] == pytest.approx(0.001)
    assert aligned.iloc[0]["light_on"] == 1


def test_add_irradiance_uses_sensor_area():
    aligned = pd.DataFrame({"power_w": [1.0]})
    result = add_irradiance(aligned, sensor_diameter_mm=2.0)
    assert result["irradiance_uw_mm2"].iloc[0] == pytest.approx(1e6 / math.pi)


from braid_opto_power_measure.analyze import split_by_light_state, plot_heatmap


def test_split_by_light_state_separates_rows():
    aligned = pd.DataFrame({"x_mm": [0, 1, 2], "light_on": [1, 0, 1]})
    light_on, light_off = split_by_light_state(aligned)
    assert list(light_on["x_mm"]) == [0, 2]
    assert list(light_off["x_mm"]) == [1]


def test_plot_heatmap_creates_output_file(tmp_path):
    aligned = pd.DataFrame({
        "x_mm": [0, 10, 20, 0, 10, 20],
        "y_mm": [0, 0, 0, 10, 10, 10],
        "irradiance_uw_mm2": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
    })
    output_path = tmp_path / "heatmap.png"
    plot_heatmap(aligned, output_path)
    assert output_path.exists()
    assert output_path.stat().st_size > 0
