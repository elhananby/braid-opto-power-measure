import pytest

from braid_opto_power_measure.light_controller import LightController


def test_pulse_writes_expected_serial_command():
    controller = LightController(port="", virtual=True)
    controller.pulse(duration_ms=300, intensity=128)
    written = controller._serial.read(controller._serial.in_waiting)
    controller.close()
    assert written == b"<300,128,0,red>\n"


def test_pulse_with_custom_color():
    controller = LightController(port="", virtual=True)
    controller.pulse(duration_ms=100, intensity=50, color="blue")
    written = controller._serial.read(controller._serial.in_waiting)
    controller.close()
    assert written == b"<100,50,0,blue>\n"


def test_pulse_rejects_duration_above_firmware_limit():
    controller = LightController(port="", virtual=True)
    try:
        with pytest.raises(ValueError):
            controller.pulse(duration_ms=3001, intensity=128)
    finally:
        controller.close()


def test_pulse_rejects_intensity_above_firmware_limit():
    controller = LightController(port="", virtual=True)
    try:
        with pytest.raises(ValueError):
            controller.pulse(duration_ms=300, intensity=256)
    finally:
        controller.close()
