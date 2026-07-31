"""Records braid tracking positions and PM100D power readings to CSV, on independent threads."""
from __future__ import annotations

import csv
import time
from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Iterable

from .braid_events import extract_position_row

POSITION_FIELDNAMES = [
    "wall_clock_ts", "trigger_timestamp", "obj_id", "frame",
    "x", "y", "z", "xvel", "yvel", "zvel",
]


def make_session_dir(output_dir: Path, session_name: str, now: datetime | None = None) -> Path:
    now = now or datetime.now()
    session_dir = Path(output_dir) / f"{now.strftime('%Y%m%d_%H%M%S')}_{session_name}"
    session_dir.mkdir(parents=True, exist_ok=False)
    return session_dir


def write_position_rows(envelopes: Iterable[dict], csv_path: Path, stop_event: Event) -> int:
    rows_written = 0
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=POSITION_FIELDNAMES)
        writer.writeheader()
        for envelope in envelopes:
            if stop_event.is_set():
                break
            row = extract_position_row(envelope)
            if row is None:
                continue
            writer.writerow({"wall_clock_ts": time.time(), **row})
            f.flush()
            rows_written += 1
    return rows_written


MAX_CONSECUTIVE_FAILURES = 3

POWER_FIELDNAMES = ["wall_clock_ts", "power", "power_units", "light_on"]


class LightState:
    def __init__(self):
        self.is_on = False


def write_power_rows(
    power_reader, csv_path: Path, stop_event: Event, light_state: "LightState | None" = None
) -> int:
    rows_written = 0
    consecutive_failures = 0
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=POWER_FIELDNAMES)
        writer.writeheader()
        while not stop_event.is_set():
            try:
                reading = power_reader.read()
            except Exception:
                consecutive_failures += 1
                if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                    stop_event.set()
                    break
                continue
            consecutive_failures = 0
            writer.writerow({
                "wall_clock_ts": reading.wall_clock_ts,
                "power": reading.power,
                "power_units": reading.power_units,
                "light_on": int(light_state.is_on) if light_state is not None else 0,
            })
            f.flush()
            rows_written += 1
    return rows_written


def run_light_cycle(
    controller, on_duration_ms: int, period_s: float, intensity: int,
    light_state: LightState, stop_event: Event,
) -> None:
    on_duration_s = on_duration_ms / 1000
    consecutive_failures = 0
    while not stop_event.is_set():
        light_state.is_on = True
        try:
            controller.pulse(on_duration_ms, intensity)
        except Exception:
            light_state.is_on = False
            consecutive_failures += 1
            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                stop_event.set()
                break
            stop_event.wait(period_s)
            continue
        consecutive_failures = 0
        stop_event.wait(on_duration_s)
        light_state.is_on = False
        stop_event.wait(max(0.0, period_s - on_duration_s))
