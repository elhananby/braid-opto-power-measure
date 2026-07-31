import csv
from datetime import datetime
from threading import Event

from braid_opto_power_measure.record import make_session_dir, write_position_rows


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
