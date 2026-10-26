"""Prototype constants and MQTT/runtime configuration.

Credentials come from the environment or a gitignored .env file — never hardcode them.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- Prototype constants (do not rename; Q_EST is the extension point) ---
RADIUS_M = 600
ELEV_MAX_M = 9
MIN_SPEED_MS = 1.5
BEARING_TOL_DEG = 25
T_SWITCH = 7
Q_EST = 20  # fixed for this prototype; replace via queue_estimate.queue_estimate_seconds
MARGIN = 4
T_EFF = T_SWITCH + Q_EST + MARGIN  # 31
MAX_HOLD_S = 50
DEFAULT_ACCURACY_M = 10
DEMO_MIN_SPEED_MS = 0.5

MQTT_CLIENT_ID = "preemption-backend"
LOCATION_TOPIC = "ambulance/+/location"
COMMAND_TOPIC_TMPL = "junction/{junction_id}/command"

BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_PATH = BACKEND_DIR / ".env"
DEFAULT_DB_PATH = BACKEND_DIR / "junctions.db"


def load_env_file(path: Path | None = None) -> None:
    """Load KEY=VALUE lines into os.environ without overwriting existing vars."""
    env_path = path or DEFAULT_ENV_PATH
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


def _truthy(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "on"}


def demo_mode() -> bool:
    return _truthy(os.environ.get("DEMO_MODE"))


def min_speed_ms() -> float:
    return DEMO_MIN_SPEED_MS if demo_mode() else MIN_SPEED_MS


def mqtt_host() -> str:
    return os.environ.get("MQTT_HOST", "").strip()


def mqtt_port() -> int:
    raw = os.environ.get("MQTT_PORT", "8883").strip()
    try:
        return int(raw)
    except ValueError:
        return 8883


def mqtt_username() -> str:
    return os.environ.get("MQTT_USERNAME", "").strip()


def mqtt_password() -> str:
    return os.environ.get("MQTT_PASSWORD", "")


def db_path() -> Path:
    override = os.environ.get("JUNCTIONS_DB", "").strip()
    return Path(override) if override else DEFAULT_DB_PATH


def require_mqtt_credentials() -> None:
    host = mqtt_host()
    user = mqtt_username()
    password = mqtt_password()
    missing = []
    if not host or host.startswith("YOUR_"):
        missing.append("MQTT_HOST")
    if not user or user.startswith("YOUR_"):
        missing.append("MQTT_USERNAME")
    if not password or password.startswith("YOUR_"):
        missing.append("MQTT_PASSWORD")
    if missing:
        raise SystemExit(
            "Missing MQTT credentials: "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill in HiveMQ Cloud values."
        )


def print_startup_banner() -> None:
    demo = demo_mode()
    print("Preemption backend starting", flush=True)
    print(
        f"DEMO_MODE={'on' if demo else 'off'}  "
        f"MIN_SPEED_MS={min_speed_ms()}  RADIUS_M={RADIUS_M}  "
        f"ELEV_MAX_M={ELEV_MAX_M}  BEARING_TOL_DEG={BEARING_TOL_DEG}",
        flush=True,
    )
    print(
        f"T_SWITCH={T_SWITCH}  Q_EST={Q_EST}  MARGIN={MARGIN}  "
        f"T_EFF={T_EFF}  MAX_HOLD_S={MAX_HOLD_S}  DEFAULT_ACCURACY_M={DEFAULT_ACCURACY_M}",
        flush=True,
    )
    print(
        f"MQTT {mqtt_host()}:{mqtt_port()}  client_id={MQTT_CLIENT_ID}  TLS port 8883 expected",
        flush=True,
    )
