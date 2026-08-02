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
    power_reader, csv_path: Path, stop_event: Event, light_state: "LightState | None" = None,
    poll_interval_s: float = 0.01,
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
            stop_event.wait(poll_interval_s)
    return rows_written


def run_light_cycle(
    controller, on_duration_ms: int, period_s: float, intensity: int,
    light_state: LightState, stop_event: Event, color: str = "red",
) -> None:
    on_duration_s = on_duration_ms / 1000
    consecutive_failures = 0
    while not stop_event.is_set():
        light_state.is_on = True
        try:
            controller.pulse(on_duration_ms, intensity, color)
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


import argparse
import json
import signal
import threading
import tomllib

import requests
import tomli_w

from .braid_events import parse_sse_chunk
from .light_controller import LightController
from .power_reader import PowerReader

COOKIE_JAR_FNAME = "braid-cookies.json"
RETRY_BACKOFF_S = 1.0


def iter_braid_events(braid_url: str, stop_event: Event):
    """Connect to braid's SSE stream and yield parsed envelopes until stop_event is set.

    Reconnects on transient connection errors, up to MAX_CONSECUTIVE_FAILURES times,
    then gives up and sets stop_event.
    """
    failures = 0
    while not stop_event.is_set():
        try:
            yield from _stream_braid_events(braid_url, stop_event)
            return
        except requests.exceptions.RequestException:
            failures += 1
            if failures >= MAX_CONSECUTIVE_FAILURES:
                stop_event.set()
                return
            stop_event.wait(RETRY_BACKOFF_S)


def _iter_sse_frames(chunks: Iterable[str]):
    """Reassemble arbitrarily-sized string pieces into complete SSE frames.

    `response.iter_content()` chunks don't respect the SSE frame delimiter
    (a blank line, i.e. "\n\n") — a chunk boundary can fall in the middle of
    a frame. This buffers pieces until each complete frame is available.
    """
    buffer = ""
    for piece in chunks:
        buffer += piece
        while "\n\n" in buffer:
            frame, buffer = buffer.split("\n\n", 1)
            yield frame


def _stream_braid_events(braid_url: str, stop_event: Event):
    session = requests.Session()
    if Path(COOKIE_JAR_FNAME).is_file():
        with open(COOKIE_JAR_FNAME) as f:
            session.cookies.update(requests.utils.cookiejar_from_dict(json.load(f)))

    r = session.get(braid_url)
    r.raise_for_status()
    with open(COOKIE_JAR_FNAME, "w") as f:
        json.dump(requests.utils.dict_from_cookiejar(session.cookies), f)

    response = session.get(
        braid_url + "events", stream=True, headers={"Accept": "text/event-stream"},
    )
    response.raise_for_status()
    for frame in _iter_sse_frames(response.iter_content(chunk_size=8192, decode_unicode=True)):
        if stop_event.is_set():
            response.close()
            return
        yield parse_sse_chunk(frame)


def load_config(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def build_session_metadata(config: dict, light_enabled: bool) -> dict:
    return {
        "power_meter": {
            "wavelength_nm": config["power_meter"]["wavelength_nm"],
            "sensor_diameter_mm": config["power_meter"]["sensor_diameter_mm"],
        },
        "light": {
            "enabled": light_enabled,
            "color": config["light"]["color"],
            "intensity": config["light"]["intensity"],
            "on_duration_ms": config["light"]["on_duration_ms"],
            "period_s": config["light"]["period_s"],
        },
    }


def write_session_metadata(session_dir: Path, metadata: dict) -> None:
    with open(session_dir / "session_metadata.toml", "wb") as f:
        tomli_w.dump(metadata, f)


def _guarded(target, stop_event: Event, *args) -> None:
    """Run target(*args); always sets stop_event afterward (success or exception).

    Ensures an unexpected exception in one recording thread doesn't leave the
    other threads silently running against a dead one.
    """
    try:
        target(*args)
    finally:
        stop_event.set()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-name", required=True)
    parser.add_argument("--duration", type=float, default=None,
                         help="stop automatically after this many seconds; omit to run until Ctrl+C")
    parser.add_argument("--output-dir", type=Path, default=Path("sessions"))
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--virtual", action="store_true",
                         help="use a simulated power meter instead of real hardware (for dry runs)")
    parser.add_argument("--no-light", action="store_true",
                         help="disable the light-cycling thread (e.g. ambient-only sweep, no Arduino connected)")
    parser.add_argument("--virtual-light", action="store_true",
                         help="use a simulated light controller instead of real hardware (for dry runs)")
    parser.add_argument("--power-interval", type=float, default=0.01,
                         help="minimum seconds between power meter reads (default: 0.01)")
    args = parser.parse_args()

    config = load_config(args.config)
    session_dir = make_session_dir(args.output_dir, args.session_name)

    light_enabled = config["light"]["enabled"] and not args.no_light
    write_session_metadata(session_dir, build_session_metadata(config, light_enabled))

    stop_event = Event()
    timer = None
    if args.duration is not None:
        timer = threading.Timer(args.duration, stop_event.set)
        timer.daemon = True
        timer.start()
    signal.signal(signal.SIGINT, lambda signum, frame: stop_event.set())

    power_reader = None
    light_controller = None
    try:
        power_reader = PowerReader(
            wavelength_nm=config["power_meter"]["wavelength_nm"],
            device_address=config["power_meter"].get("device_address", ""),
            virtual=args.virtual,
        )
        light_state = LightState()

        threads = [
            threading.Thread(
                target=_guarded,
                args=(write_position_rows, stop_event,
                      iter_braid_events(config["braid"]["url"], stop_event),
                      session_dir / "braid_positions.csv", stop_event),
            ),
            threading.Thread(
                target=_guarded,
                args=(write_power_rows, stop_event,
                      power_reader, session_dir / "power.csv", stop_event, light_state,
                      args.power_interval),
            ),
        ]

        if light_enabled:
            light_controller = LightController(
                port=config["light"]["port"],
                baud_rate=config["light"]["baud_rate"],
                virtual=args.virtual_light,
            )
            threads.append(threading.Thread(
                target=_guarded,
                args=(run_light_cycle, stop_event,
                      light_controller, config["light"]["on_duration_ms"],
                      config["light"]["period_s"], config["light"]["intensity"],
                      light_state, stop_event, config["light"]["color"]),
            ))

        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        if timer is not None:
            timer.cancel()
        if power_reader is not None:
            power_reader.close()
        if light_controller is not None:
            light_controller.close()

    print(f"Session saved to {session_dir}")


if __name__ == "__main__":
    main()
