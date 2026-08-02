import csv
from datetime import datetime
from threading import Event

from braid_opto_power_measure.record import make_session_dir, write_position_rows

import signal
import subprocess
import sys
import threading
import time

from braid_opto_power_measure.light_controller import LightController
from braid_opto_power_measure.power_reader import PowerReader, PowerReading
from braid_opto_power_measure.record import LightState, run_light_cycle, write_power_rows


def _update_envelope(obj_id, frame, x, y, z, trigger_timestamp=1.0):
    return {
        "trigger_timestamp": trigger_timestamp,
        "msg": {"Update": {
            "obj_id": obj_id, "frame": frame, "x": x, "y": y, "z": z,
            "xvel": 0.0, "yvel": 0.0, "zvel": 0.0,
            "P00": 0, "P01": 0, "P02": 0, "P11": 0, "P12": 0,
            "P22": 0, "P33": 0, "P44": 0, "P55": 0,
        }},
    }


def test_make_session_dir_creates_timestamped_directory(tmp_path):
    now = datetime(2026, 7, 31, 12, 0, 0)
    session_dir = make_session_dir(tmp_path, "foo", now=now)
    assert session_dir == tmp_path / "20260731_120000_foo"
    assert session_dir.is_dir()


def test_write_position_rows_writes_updates_and_skips_death(tmp_path):
    envelopes = [
        _update_envelope(1, 10, 0.1, 0.2, 0.3),
        {"trigger_timestamp": 2.0, "msg": {"Death": 1}},
        _update_envelope(2, 11, 0.4, 0.5, 0.6),
    ]
    csv_path = tmp_path / "positions.csv"

    count = write_position_rows(envelopes, csv_path, Event())

    assert count == 2
    with open(csv_path) as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["obj_id"] == "1"
    assert rows[0]["frame"] == "10"
    assert rows[1]["obj_id"] == "2"


def test_write_position_rows_stops_when_event_set(tmp_path):
    stop_event = Event()

    def envelopes():
        yield _update_envelope(1, 1, 0, 0, 0)
        stop_event.set()
        yield _update_envelope(2, 2, 0, 0, 0)

    csv_path = tmp_path / "positions.csv"
    count = write_position_rows(envelopes(), csv_path, stop_event)

    assert count == 1


def test_write_power_rows_with_virtual_meter_and_no_light(tmp_path):
    reader = PowerReader(wavelength_nm=850, virtual=True)
    stop_event = threading.Event()
    csv_path = tmp_path / "power.csv"

    threading.Timer(0.2, stop_event.set).start()
    count = write_power_rows(reader, csv_path, stop_event)
    reader.close()

    assert count >= 1
    with open(csv_path) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == count
    assert rows[0]["power_units"] == "W"
    assert rows[0]["light_on"] == "0"


def test_write_power_rows_reflects_light_state(tmp_path):
    reader = PowerReader(wavelength_nm=850, virtual=True)
    light_state = LightState()
    light_state.is_on = True
    stop_event = threading.Event()
    csv_path = tmp_path / "power.csv"

    threading.Timer(0.1, stop_event.set).start()
    write_power_rows(reader, csv_path, stop_event, light_state)
    reader.close()

    with open(csv_path) as f:
        rows = list(csv.DictReader(f))
    assert all(row["light_on"] == "1" for row in rows)


def test_run_light_cycle_pulses_and_toggles_state():
    controller = LightController(port="", virtual=True)
    light_state = LightState()
    stop_event = threading.Event()

    thread = threading.Thread(
        target=run_light_cycle,
        args=(controller, 50, 0.2, 128, light_state, stop_event),
    )
    thread.start()
    time.sleep(0.02)
    assert light_state.is_on is True
    time.sleep(0.08)
    assert light_state.is_on is False

    stop_event.set()
    thread.join(timeout=1)
    controller.close()


class _FlakyPowerReader:
    def __init__(self, fail_times):
        self.fail_times = fail_times
        self.calls = 0

    def read(self):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("simulated USB hiccup")
        return PowerReading(wall_clock_ts=time.time(), power=0.001, power_units="W")


class _AlwaysFailingPowerReader:
    def read(self):
        raise RuntimeError("permanent USB failure")


class _AlwaysFailingLightController:
    def pulse(self, duration_ms, intensity, color="red"):
        raise RuntimeError("simulated serial write failure")


def test_write_power_rows_recovers_from_transient_failure(tmp_path):
    reader = _FlakyPowerReader(fail_times=2)
    stop_event = threading.Event()
    csv_path = tmp_path / "power.csv"

    threading.Timer(0.05, stop_event.set).start()
    count = write_power_rows(reader, csv_path, stop_event)

    assert count >= 1
    assert reader.calls > 2


def test_write_power_rows_stops_after_max_consecutive_failures(tmp_path):
    reader = _AlwaysFailingPowerReader()
    stop_event = threading.Event()
    csv_path = tmp_path / "power.csv"

    count = write_power_rows(reader, csv_path, stop_event)

    assert count == 0
    assert stop_event.is_set()


def test_run_light_cycle_stops_after_max_consecutive_failures():
    controller = _AlwaysFailingLightController()
    light_state = LightState()
    stop_event = threading.Event()

    run_light_cycle(controller, 50, 0.01, 128, light_state, stop_event)

    assert stop_event.is_set()
    assert light_state.is_on is False


import tomllib

import requests

from braid_opto_power_measure import record
from braid_opto_power_measure.record import build_session_metadata, write_session_metadata


def test_iter_braid_events_retries_transient_connection_errors(monkeypatch):
    monkeypatch.setattr(record, "RETRY_BACKOFF_S", 0.01)
    calls = {"count": 0}

    def fake_stream(braid_url, stop_event):
        calls["count"] += 1
        if calls["count"] < 2:
            raise requests.exceptions.ConnectionError("simulated disconnect")
        yield {"trigger_timestamp": 1.0, "msg": {"Death": 1}}

    monkeypatch.setattr(record, "_stream_braid_events", fake_stream)
    stop_event = threading.Event()

    events = list(record.iter_braid_events("http://example/", stop_event))

    assert events == [{"trigger_timestamp": 1.0, "msg": {"Death": 1}}]
    assert calls["count"] == 2
    assert not stop_event.is_set()


def test_iter_braid_events_stops_after_max_consecutive_failures(monkeypatch):
    monkeypatch.setattr(record, "RETRY_BACKOFF_S", 0.01)

    def fake_stream(braid_url, stop_event):
        raise requests.exceptions.ConnectionError("simulated disconnect")
        yield  # pragma: no cover - unreachable; keeps this a generator function

    monkeypatch.setattr(record, "_stream_braid_events", fake_stream)
    stop_event = threading.Event()

    events = list(record.iter_braid_events("http://example/", stop_event))

    assert events == []
    assert stop_event.is_set()


def test_build_session_metadata_reflects_config_and_light_enabled():
    config = {
        "power_meter": {"wavelength_nm": 625, "sensor_diameter_mm": 9.5, "device_address": ""},
        "light": {
            "enabled": True, "port": "/dev/opto_trigger", "baud_rate": 115200,
            "color": "red", "intensity": 128, "on_duration_ms": 300, "period_s": 10.0,
        },
    }
    metadata = build_session_metadata(config, light_enabled=False)
    assert metadata["light"]["enabled"] is False
    assert metadata["light"]["intensity"] == 128
    assert metadata["power_meter"]["wavelength_nm"] == 625


def test_write_session_metadata_writes_valid_toml(tmp_path):
    metadata = {
        "power_meter": {"wavelength_nm": 625, "sensor_diameter_mm": 9.5},
        "light": {"enabled": True, "color": "red", "intensity": 128, "on_duration_ms": 300, "period_s": 10.0},
    }
    write_session_metadata(tmp_path, metadata)
    with open(tmp_path / "session_metadata.toml", "rb") as f:
        loaded = tomllib.load(f)
    assert loaded == metadata


from braid_opto_power_measure.record import _iter_sse_frames


def test_iter_sse_frames_reassembles_arbitrarily_split_chunks():
    raw = 'event: braid\ndata: {"a": 1}\n\nevent: braid\ndata: {"a": 2}\n\n'
    pieces = [raw[i : i + 3] for i in range(0, len(raw), 3)]  # arbitrary 3-char chunks
    frames = list(_iter_sse_frames(pieces))
    assert frames == [
        'event: braid\ndata: {"a": 1}',
        'event: braid\ndata: {"a": 2}',
    ]


def test_main_exits_promptly_on_sigint_before_duration_elapses(tmp_path):
    config_path = tmp_path / "config.toml"
    config_path.write_text("""
[braid]
url = "http://127.0.0.1:1/"

[power_meter]
wavelength_nm = 625
device_address = ""
sensor_diameter_mm = 9.5

[leds]
square_side_mm = 100.0

[light]
enabled = false
port = ""
baud_rate = 115200
color = "red"
intensity = 128
on_duration_ms = 300
period_s = 10.0
""")
    proc = subprocess.Popen(
        [sys.executable, "-m", "braid_opto_power_measure.record",
         "--session-name", "sigint_test", "--duration", "30",
         "--virtual", "--no-light",
         "--output-dir", str(tmp_path / "sessions"),
         "--config", str(config_path)],
        cwd=tmp_path,
    )
    time.sleep(1.0)
    proc.send_signal(signal.SIGINT)
    proc.wait(timeout=5)  # would previously hang until the full 30s duration (or need SIGKILL)
