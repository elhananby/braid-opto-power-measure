import pytest

from braid_opto_power_measure.braid_events import parse_sse_chunk, extract_position_row


def test_parse_sse_chunk_valid():
    chunk = 'event: braid\ndata: {"v": 3, "msg": {"Update": {"obj_id": 1}}}'
    assert parse_sse_chunk(chunk) == {"v": 3, "msg": {"Update": {"obj_id": 1}}}


def test_parse_sse_chunk_invalid_raises():
    with pytest.raises(ValueError):
        parse_sse_chunk("garbage")


def _update_payload(obj_id, frame, x, y, z):
    return {
        "obj_id": obj_id, "frame": frame, "x": x, "y": y, "z": z,
        "xvel": 0.0, "yvel": 0.0, "zvel": 0.0,
        "P00": 0.0, "P01": 0.0, "P02": 0.0, "P11": 0.0, "P12": 0.0,
        "P22": 0.0, "P33": 0.0, "P44": 0.0, "P55": 0.0,
    }


def test_extract_position_row_from_update():
    envelope = {
        "v": 3, "latency": 0.001, "synced_frame": 100,
        "trigger_timestamp": 1234.5,
        "msg": {"Update": _update_payload(1, 100, 0.1, 0.2, 0.3)},
    }
    row = extract_position_row(envelope)
    assert row == {
        "trigger_timestamp": 1234.5, "obj_id": 1, "frame": 100,
        "x": 0.1, "y": 0.2, "z": 0.3, "xvel": 0.0, "yvel": 0.0, "zvel": 0.0,
    }


def test_extract_position_row_from_birth_same_shape_as_update():
    envelope = {
        "trigger_timestamp": 5.0,
        "msg": {"Birth": _update_payload(2, 5, 0.0, 0.0, 0.0)},
    }
    row = extract_position_row(envelope)
    assert row["obj_id"] == 2
    assert row["frame"] == 5


def test_extract_position_row_from_death_returns_none():
    envelope = {"trigger_timestamp": 1.0, "msg": {"Death": 3}}
    assert extract_position_row(envelope) is None
