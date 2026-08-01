"""Thin wrapper around pyThorlabsPM100x for reading power measurements."""
from __future__ import annotations

import time
from dataclasses import dataclass

from pyThorlabsPM100x.driver import ThorlabsPM100x


@dataclass
class PowerReading:
    wall_clock_ts: float
    power: float
    power_units: str


class PowerReader:
    def __init__(self, wavelength_nm: int, device_address: str = "", virtual: bool = False):
        self._device = ThorlabsPM100x(model="PM100D", virtual=virtual)
        devices = self._device.list_devices()
        if not devices:
            raise RuntimeError("no PM100D devices found")

        candidates = [device_address] if device_address else [dev[0] for dev in devices]
        last_error: ValueError | None = None
        for addr in candidates:
            self._device.connect_device(device_addr=addr)
            try:
                self._device.wavelength = wavelength_nm
                break
            except ValueError as exc:
                last_error = exc
                self._device.disconnect_device()
        else:
            raise RuntimeError(
                f"No PM100D device among {candidates} supports wavelength_nm={wavelength_nm} "
                f"(last error: {last_error})"
            )

    def read(self) -> PowerReading:
        power, units = self._device.power
        return PowerReading(wall_clock_ts=time.time(), power=power, power_units=units)

    def close(self) -> None:
        self._device.disconnect_device()
