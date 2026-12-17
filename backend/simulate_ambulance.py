"""Publish a fake straight-line approach to J1 using the Android app payload format."""

from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
from pathlib import Path

from config import (
    DEFAULT_ACCURACY_M,
    load_env_file,
    mqtt_host,
    mqtt_password,
    mqtt_port,
    mqtt_username,
    require_mqtt_credentials,
)
from geometry import haversine_m, offset_latlon
from junctions import connect, init_db, load_junctions
from mqtt_service import _build_client


def _dumps(obj: dict) -> str:
    return json.dumps(obj, separators=(",", ":"))


def simulate(amb_id: str, speed: float, interval: float, start_m: float, overrun_m: float) -> None:
    require_mqtt_credentials()
    conn = connect()
    init_db(conn)
    junctions = load_junctions(conn)
    conn.close()
    j1 = next((j for j in junctions if j.junction_id == "J1"), None)
    if j1 is None:
        raise SystemExit("J1 is not in the junction table.")

    # Start north of J1 and drive south through it (vehicle heading 180°).
    north_m = start_m

    client_id = f"sim-{amb_id}"
    client = _build_client(client_id)
    client.username_pw_set(mqtt_username(), mqtt_password())
    client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    print(f"Simulator connecting to {mqtt_host()}:{mqtt_port()} as {client_id}", flush=True)
    client.connect(mqtt_host(), mqtt_port(), keepalive=30)
    client.loop_start()
    time.sleep(0.6)

    topic = f"ambulance/{amb_id}/location"
    print(
        f"Driving south at {speed} m/s from {start_m:.0f}m north of J1 "
        f"({j1.latitude:.6f},{j1.longitude:.6f}); interval={interval}s",
        flush=True,
    )

    try:
        while north_m > -overrun_m:
            lat, lon = offset_latlon(j1.latitude, j1.longitude, east_m=0.0, north_m=north_m)
            dist = haversine_m(lat, lon, j1.latitude, j1.longitude)
            heading = 180.0
            payload = {
                "ambulance_id": amb_id,
                "severity": "High",
                "lat": lat,
                "long": lon,
                "speed": speed,
                "altitude": j1.elevation,
                "accuracy": DEFAULT_ACCURACY_M,
                "bearing": heading,
                "timestamp": int(time.time() * 1000),
            }
            body = _dumps(payload)
            client.publish(topic, body, qos=1)
            print(f"pub dist={dist:.0f}m north_offset={north_m:.0f}m {body}", flush=True)
            north_m -= speed * interval
            time.sleep(interval)
    except KeyboardInterrupt:
        print("Simulator stopped", flush=True)
    finally:
        client.loop_stop()
        client.disconnect()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Fake ambulance approach to J1")
    parser.add_argument("--speed", type=float, default=10.0, help="Speed in m/s (default 10)")
    parser.add_argument("--amb-id", default="AMB01", help="ambulance_id (default AMB01)")
    parser.add_argument("--interval", type=float, default=1.0, help="Publish interval seconds")
    parser.add_argument("--env", default=None, help="Path to .env")
    args = parser.parse_args(argv)
    load_env_file(Path(args.env) if args.env else None)
    simulate(args.amb_id, args.speed, args.interval, start_m=700.0, overrun_m=800.0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
