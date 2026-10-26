"""Location payload parsing — matches the Android app contract exactly."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Optional


def _as_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.strip():
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _as_required_float(value: Any) -> Optional[float]:
    parsed = _as_float(value)
    return parsed


@dataclass(frozen=True)
class LocationUpdate:
    ambulance_id: str
    severity: str
    lat: float
    longitude: float
    speed: float
    altitude: Optional[float]
    accuracy: Optional[float]
    bearing: Optional[float]
    timestamp: int


def parse_location(topic: str, payload: bytes | str) -> Optional[LocationUpdate]:
    """Return a LocationUpdate or None if the message is malformed."""
    try:
        if isinstance(payload, bytes):
            text = payload.decode("utf-8")
        else:
            text = payload
        data = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
        print("ignored: malformed JSON", flush=True)
        return None

    if not isinstance(data, dict):
        print("ignored: payload is not an object", flush=True)
        return None

    ambulance_id = data.get("ambulance_id")
    if not ambulance_id:
        parts = topic.split("/")
        if len(parts) >= 3 and parts[0] == "ambulance":
            ambulance_id = parts[1]
    if not ambulance_id or not isinstance(ambulance_id, str):
        print("ignored: missing ambulance_id", flush=True)
        return None

    lat = _as_required_float(data.get("lat"))
    longitude = _as_required_float(data.get("long"))
    speed = _as_required_float(data.get("speed"))
    if lat is None or longitude is None or speed is None:
        print("ignored: missing lat/long/speed", flush=True)
        return None

    ts_raw = data.get("timestamp", 0)
    try:
        timestamp = int(ts_raw)
    except (TypeError, ValueError):
        timestamp = 0

    severity = data.get("severity")
    if not isinstance(severity, str):
        severity = ""

    return LocationUpdate(
        ambulance_id=ambulance_id,
        severity=severity,
        lat=lat,
        longitude=longitude,
        speed=speed,
        altitude=_as_float(data.get("altitude")),
        accuracy=_as_float(data.get("accuracy")),
        bearing=_as_float(data.get("bearing")),
        timestamp=timestamp,
    )
