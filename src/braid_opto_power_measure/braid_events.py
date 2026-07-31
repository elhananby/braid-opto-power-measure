"""Parsing for braid's real-time SSE event stream (GET /events)."""
from __future__ import annotations

import json

DATA_PREFIX = "data: "

_POSITION_PAYLOAD_FIELDS = ("obj_id", "frame", "x", "y", "z", "xvel", "yvel", "zvel")


def parse_sse_chunk(chunk: str) -> dict:
    """Parse one `event: braid\ndata: {...}` SSE chunk into its JSON payload."""
    lines = chunk.strip().split("\n")
    if len(lines) != 2 or lines[0] != "event: braid" or not lines[1].startswith(DATA_PREFIX):
        raise ValueError(f"unexpected SSE chunk: {chunk!r}")
    return json.loads(lines[1][len(DATA_PREFIX):])


def extract_position_row(envelope: dict) -> dict | None:
    """Flatten an Update/Birth envelope into a position row, or None for Death/other."""
    msg = envelope.get("msg", {})
    payload = msg.get("Update") or msg.get("Birth")
    if payload is None:
        return None
    row = {field: payload[field] for field in _POSITION_PAYLOAD_FIELDS}
    return {"trigger_timestamp": envelope.get("trigger_timestamp"), **row}
