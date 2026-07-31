import math

from braid_opto_power_measure.units import dbm_to_watts, power_to_irradiance_uw_per_mm2


def test_dbm_to_watts_zero_dbm_is_one_milliwatt():
    assert math.isclose(dbm_to_watts(0), 0.001)


def test_dbm_to_watts_ten_dbm_is_ten_milliwatts():
    assert math.isclose(dbm_to_watts(10), 0.01)


def test_power_to_irradiance_matches_known_area():
    # sensor_diameter=2mm -> area = pi mm^2; 1W = 1e6 uW -> irradiance = 1e6/pi uW/mm^2
    result = power_to_irradiance_uw_per_mm2(1.0, sensor_diameter_mm=2.0)
    assert math.isclose(result, 1e6 / math.pi, rel_tol=1e-9)
