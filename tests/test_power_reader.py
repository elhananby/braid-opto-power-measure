import time

from braid_opto_power_measure.power_reader import PowerReader


def test_power_reader_virtual_mode_reads_power():
    reader = PowerReader(wavelength_nm=850, virtual=True)
    try:
        reading = reader.read()
        assert 0.0 <= reading.power <= 2.0
        assert reading.power_units == "W"
        assert reading.wall_clock_ts <= time.time()
    finally:
        reader.close()


def test_power_reader_raises_if_no_matching_device():
    try:
        PowerReader(wavelength_nm=850, device_address="NOT_A_REAL_ADDRESS", virtual=True)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for an unknown device address")
