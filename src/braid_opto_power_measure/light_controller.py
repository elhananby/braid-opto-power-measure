"""Serial interface to the opto_trigger Arduino firmware.

Protocol (see /home/nfc/src/OptoFly/arduino/firmware/opto_trigger/opto_trigger.ino):
a single command `<duration_ms,intensity,frequency,color>` triggers one pulse; the
Arduino blocks internally for duration_ms then turns the LED back off, so the host
only needs to send the command once per pulse.
"""
from __future__ import annotations

import serial


class LightController:
    def __init__(self, port: str, baud_rate: int = 115200, virtual: bool = False):
        url = "loop://" if virtual else port
        self._serial = serial.serial_for_url(url, baudrate=baud_rate, timeout=1)

    def pulse(self, duration_ms: int, intensity: int, color: str = "red") -> None:
        if not (0 <= duration_ms <= 3000):
            raise ValueError(f"duration_ms must be between 0 and 3000, got {duration_ms}")
        if not (0 <= intensity <= 255):
            raise ValueError(f"intensity must be between 0 and 255, got {intensity}")
        command = f"<{duration_ms},{intensity},0,{color}>\n"
        self._serial.write(command.encode())

    def close(self) -> None:
        self._serial.close()
