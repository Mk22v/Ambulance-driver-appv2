"""SQLite junction table: created and seeded on first run."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from config import DEFAULT_DB_PATH

# Placeholder Bengaluru CBD — replace with the real J1 GPS before a field demo.
J1_ID = "J1"
J1_NAME = "EDIT ME - Bengaluru placeholder"
J1_LAT = 12.9716
J1_LON = 77.5946
J1_ELEV_M = 920.0
J1_APPROACH_BEARINGS = [[315, 45], [45, 135], [135, 225], [225, 315]]

SCHEMA = """
CREATE TABLE IF NOT EXISTS junctions (
    junction_id TEXT PRIMARY KEY,
    name TEXT,
    latitude REAL,
    longitude REAL,
    elevation REAL,
    approach_bearings TEXT
);
"""


@dataclass(frozen=True)
class Junction:
    junction_id: str
    name: str
    latitude: float
    longitude: float
    elevation: float
    approach_bearings: list[list[float]]


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(SCHEMA)
    conn.execute(
        """
        INSERT OR IGNORE INTO junctions
            (junction_id, name, latitude, longitude, elevation, approach_bearings)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            J1_ID,
            J1_NAME,
            J1_LAT,
            J1_LON,
            J1_ELEV_M,
            json.dumps(J1_APPROACH_BEARINGS),
        ),
    )
    conn.commit()


def _row_to_junction(row: sqlite3.Row) -> Junction:
    bearings = json.loads(row["approach_bearings"])
    return Junction(
        junction_id=row["junction_id"],
        name=row["name"],
        latitude=float(row["latitude"]),
        longitude=float(row["longitude"]),
        elevation=float(row["elevation"]),
        approach_bearings=bearings,
    )


def load_junctions(conn: sqlite3.Connection) -> list[Junction]:
    rows = conn.execute("SELECT * FROM junctions ORDER BY junction_id").fetchall()
    return [_row_to_junction(r) for r in rows]


def set_j1_coords(
    conn: sqlite3.Connection,
    latitude: float,
    longitude: float,
    elevation: Optional[float] = None,
    name: Optional[str] = None,
) -> Junction:
    init_db(conn)
    existing = conn.execute(
        "SELECT elevation, name FROM junctions WHERE junction_id = ?", (J1_ID,)
    ).fetchone()
    elev = elevation if elevation is not None else (float(existing["elevation"]) if existing else J1_ELEV_M)
    label = name if name is not None else (existing["name"] if existing else J1_NAME)
    conn.execute(
        """
        INSERT INTO junctions (junction_id, name, latitude, longitude, elevation, approach_bearings)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(junction_id) DO UPDATE SET
            name = excluded.name,
            latitude = excluded.latitude,
            longitude = excluded.longitude,
            elevation = excluded.elevation
        """,
        (J1_ID, label, latitude, longitude, elev, json.dumps(J1_APPROACH_BEARINGS)),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM junctions WHERE junction_id = ?", (J1_ID,)).fetchone()
    return _row_to_junction(row)
