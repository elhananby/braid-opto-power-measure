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
