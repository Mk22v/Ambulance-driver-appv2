"""HiveMQ Cloud MQTT client: paho-mqtt 2.x VERSION2, with 1.x fallback."""

from __future__ import annotations

import json
import ssl
import threading
import time
from typing import Any, Callable, Optional

from config import COMMAND_TOPIC_TMPL, LOCATION_TOPIC, MQTT_CLIENT_ID, mqtt_password, mqtt_username

try:
    import paho.mqtt.client as mqtt
except ImportError as exc:  # pragma: no cover
    raise SystemExit("paho-mqtt is required. pip install -r requirements.txt") from exc


def _build_client(client_id: str) -> mqtt.Client:
    callback_api = getattr(mqtt, "CallbackAPIVersion", None)
    if callback_api is not None:
        version2 = getattr(callback_api, "VERSION2", None)
        if version2 is not None:
            return mqtt.Client(callback_api_version=version2, client_id=client_id)
    return mqtt.Client(client_id=client_id)


def _reason_ok(reason_code: Any) -> bool:
    if reason_code is None:
        return True
    if hasattr(reason_code, "is_failure"):
        try:
            return not reason_code.is_failure
        except Exception:
            pass
    try:
        return int(reason_code) == 0
    except (TypeError, ValueError):
        return str(reason_code) in {"0", "Success"}


def command_payload(action: str) -> str:
    return json.dumps({"action": action}, separators=(",", ":"))


class MqttPreemptionClient:
    def __init__(
        self,
        host: str,
        port: int,
        on_location: Callable[[str, bytes], None],
        client_id: str = MQTT_CLIENT_ID,
    ) -> None:
        self.host = host
        self.port = port
        self._on_location = on_location
        self._connected = False
        self.client = _build_client(client_id)
        self.client.username_pw_set(mqtt_username(), mqtt_password())
        self.client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
        self.client.tls_insecure_set(False)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    def is_connected(self) -> bool:
        try:
            return bool(self._connected and self.client.is_connected())
        except Exception:
            return self._connected

    def connect(self) -> None:
        print(f"Connecting to {self.host}:{self.port} (TLS) as {MQTT_CLIENT_ID}", flush=True)
        self.client.connect(self.host, self.port, keepalive=30)

    def loop_forever(self) -> None:
        self.client.loop_forever(retry_first_connection=True)

    def stop(self) -> None:
        try:
            self.client.disconnect()
        except Exception:
            pass
        try:
            self.client.loop_stop()
        except Exception:
            pass

    def publish_command(self, junction_id: str, action: str) -> bool:
        if not self.is_connected():
            return False
        topic = COMMAND_TOPIC_TMPL.format(junction_id=junction_id)
        payload = command_payload(action)
        try:
            info = self.client.publish(topic, payload, qos=1)
        except Exception as exc:
            print(f"[{junction_id}] publish error: {exc}", flush=True)
            return False
        rc = getattr(info, "rc", 1)
        return rc == mqtt.MQTT_ERR_SUCCESS

    def _on_connect(self, client: mqtt.Client, userdata: Any, flags: Any, *extra: Any) -> None:
        reason = extra[0] if extra else flags
        if _reason_ok(reason):
            self._connected = True
            print(f"Connected to {self.host}:{self.port}", flush=True)
            client.subscribe(LOCATION_TOPIC, qos=1)
            print(f"Subscribed {LOCATION_TOPIC} QoS 1", flush=True)
        else:
            self._connected = False
            print(f"Connect refused: {reason}", flush=True)

    def _on_disconnect(self, client: mqtt.Client, userdata: Any, *extra: Any) -> None:
        self._connected = False
        reason: Optional[Any] = extra[-1] if extra else None
        if len(extra) >= 2:
            reason = extra[1]
        print(f"Disconnected from broker ({reason}); paho will reconnect with backoff", flush=True)

    def _on_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        try:
            self._on_location(msg.topic, msg.payload)
        except Exception as exc:
            print(f"handler error (ignored): {exc}", flush=True)


def start_watchdog(tick: Callable[[], None], stop_event: threading.Event) -> threading.Thread:
    def loop() -> None:
        while not stop_event.wait(1.0):
            try:
                tick()
            except Exception as exc:
                print(f"watchdog error: {exc}", flush=True)

    thread = threading.Thread(target=loop, name="preemption-watchdog", daemon=True)
    thread.start()
    return thread


def shutdown_sleep_flush(seconds: float = 0.5) -> None:
    time.sleep(seconds)
