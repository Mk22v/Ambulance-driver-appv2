"""Ambulance traffic-signal preemption backend (prototype)."""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading

from config import (
    db_path,
    demo_mode,
    load_env_file,
    mqtt_host,
    mqtt_port,
    print_startup_banner,
    require_mqtt_credentials,
)
from engine import PreemptionEngine
from junctions import connect, init_db, load_junctions, set_j1_coords
from models import parse_location
from mqtt_service import MqttPreemptionClient, start_watchdog, shutdown_sleep_flush


def _apply_demo_flag(demo: bool) -> None:
    if demo:
        os.environ["DEMO_MODE"] = "1"


def _run_set_j1(lat: float, lon: float, elev: float | None) -> None:
    conn = connect(db_path())
    init_db(conn)
    j = set_j1_coords(conn, lat, lon, elev)
    conn.close()
    print(
        f"Updated {j.junction_id}: lat={j.latitude} lon={j.longitude} "
        f"elev={j.elevation} name={j.name}",
        flush=True,
    )


def run_backend() -> None:
    require_mqtt_credentials()
    print_startup_banner()

    conn = connect(db_path())
    init_db(conn)
    junctions = load_junctions(conn)
    conn.close()
    if not junctions:
        raise SystemExit("No junctions in the database.")
    for j in junctions:
        print(
            f"Junction {j.junction_id}  {j.name}  "
            f"({j.latitude}, {j.longitude}) elev={j.elevation}m",
            flush=True,
        )

    stop_event = threading.Event()
    mqtt_holder: dict[str, MqttPreemptionClient] = {}

    def connected() -> bool:
        client = mqtt_holder.get("c")
        return bool(client and client.is_connected())

    clock = __import__("time").time
    # publisher is wired after client exists; Engine holds a proxy.
    class _Publisher:
        def publish_command(self, junction_id: str, action: str) -> bool:
            client = mqtt_holder.get("c")
            if client is None:
                return False
            return client.publish_command(junction_id, action)

    engine = PreemptionEngine(junctions, _Publisher(), clock=clock, connected=connected)

    def on_location(topic: str, payload: bytes) -> None:
        loc = parse_location(topic, payload)
        if loc is None:
            return
        engine.handle_location(loc)

    mqtt_client = MqttPreemptionClient(mqtt_host(), mqtt_port(), on_location)
    mqtt_holder["c"] = mqtt_client

    def handle_stop(signum, _frame) -> None:
        print(f"Signal {signum}: releasing triggered junctions and exiting", flush=True)
        stop_event.set()
        engine.shutdown_releases()
        shutdown_sleep_flush(0.4)
        mqtt_client.stop()

    signal.signal(signal.SIGINT, handle_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_stop)

    start_watchdog(engine.check_timeouts, stop_event)
    mqtt_client.connect()
    try:
        mqtt_client.loop_forever()
    finally:
        if not stop_event.is_set():
            engine.shutdown_releases()
            mqtt_client.stop()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ambulance preemption backend")
    parser.add_argument("--demo", action="store_true", help="DEMO_MODE: MIN_SPEED_MS=0.5")
    parser.add_argument(
        "--set-j1",
        nargs="+",
        metavar="VAL",
        help="Update J1 coordinates: LAT LON [ELEV] then exit",
    )
    parser.add_argument("--env", default=None, help="Path to .env file")
    args = parser.parse_args(argv)

    from pathlib import Path

    load_env_file(Path(args.env) if args.env else None)
    _apply_demo_flag(args.demo or demo_mode())

    if args.set_j1:
        if len(args.set_j1) < 2:
            raise SystemExit("Usage: --set-j1 LAT LON [ELEV]")
        lat = float(args.set_j1[0])
        lon = float(args.set_j1[1])
        elev = float(args.set_j1[2]) if len(args.set_j1) > 2 else None
        _run_set_j1(lat, lon, elev)
        return

    run_backend()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
