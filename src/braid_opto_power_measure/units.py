"""Unit conversions for power/irradiance calculations."""
from __future__ import annotations

import math


def dbm_to_watts(dbm: float) -> float:
    """Convert a power reading in dBm to Watts."""
    return 10 ** (dbm / 10) / 1000


def power_to_irradiance_uw_per_mm2(power_w: float, sensor_diameter_mm: float) -> float:
    """Convert a power reading (Watts) falling on a circular sensor to irradiance (uW/mm^2)."""
    area_mm2 = math.pi * (sensor_diameter_mm / 2) ** 2
    return (power_w * 1e6) / area_mm2
