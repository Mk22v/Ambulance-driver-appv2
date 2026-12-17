# MQTT message reference

[Project overview](../README.md) · [Decision rules](architecture.md) · [Test broker setup](../SETUP.md#2-configure-a-test-broker)

The demo uses MQTT over TLS on port 8883. The app, simulator and backend publish JSON at QoS 1. An observer can receive messages at a lower subscription QoS. A subscriber may also receive duplicates.

| Topic | Publisher | Subscriber |
| --- | --- | --- |
| `ambulance/{ambulance_id}/location` | Android app or simulator | Backend via `ambulance/+/location` |
| `junction/{junction_id}/command` | Backend | ESP8266 LED model or test subscriber |
| `junction/{junction_id}/heartbeat` | ESP8266 | Optional test subscriber |
| `junction/{junction_id}/status` | ESP8266 or broker Last Will | Optional test subscriber |

## Location update

Example on `ambulance/AMB01/location`, using synthetic coordinates north of the sample junction.

```json
{
  "ambulance_id": "AMB01",
  "severity": "High",
  "lat": 12.9743,
  "long": 77.5946,
  "speed": 10.0,
  "altitude": 920.0,
  "accuracy": 10.0,
  "bearing": 180.0,
  "timestamp": 1767225600000
}
```

| Field | Meaning and handling |
| --- | --- |
| `ambulance_id` | Vehicle identifier. The parser can fall back to the topic's second segment. |
| `severity` | Trip severity selected in the app. Defaults to an empty string if missing. |
| `lat`, `long` | Required coordinates in decimal degrees. The longitude key is **`long`**. |
| `speed` | Required in metres per second. Android sends zero if unavailable. The journey screen displays km/h. |
| `altitude` | Metres, or `null` to skip the elevation check. |
| `accuracy` | Horizontal accuracy in metres, or `null` to use a 10 m margin. |
| `bearing` | Direction of travel in degrees clockwise from north. A `null` bearing skips approach evaluation. |
| `timestamp` | Unix time in milliseconds. The engine uses its own clock for timeouts. |

Compare the [Android serializer](../app/src/main/java/com/ambulance/driver/data/LocationPayload.kt) with the [Python parser](../backend/models.py). The destination hospital and login fields are absent from the payload.

## Junction command

On `junction/J1/command`, the backend publishes one of two messages.

| Message | Request |
| --- | --- |
| `{"action":"preempt"}` | Request priority at J1. |
| `{"action":"release"}` | End the request at J1. |

The topic identifies the junction. The command body contains only the action. The backend sends non-retained commands. The [sketch](../firmware/esp8266/junction_firmware/junction_firmware.ino) subscribes at QoS 1. It searches the first 127 payload bytes for the text `preempt` or `release`, in that order. It does not validate a JSON schema or verify a signature. Send only the two messages above.

## Board telemetry

The board uses client ID `junction-J1`. Its ordinary publishes use QoS 0 with [PubSubClient](https://github.com/knolleary/pubsubclient#limitations).

| Topic | Payload | Retained |
| --- | --- | --- |
| `junction/J1/heartbeat` | For example, `{"junction_id":"J1","phase":"GREEN","t_in_phase":7}` | No |
| `junction/J1/status` | Plain text `online` after the board connects | Yes |
| `junction/J1/status` | Plain text `offline` from the broker's Last Will at QoS 1 after unexpected loss | Yes |

While connected, the board aims to publish a heartbeat every five seconds. It reports `RED` during both normal red and the flashing warning. The timer counts whole seconds since the most recent state change and resets on entry to warning and again on entry to green.

The backend listens only to `ambulance/+/location`. It does not use the heartbeat or availability messages as acknowledgements or inputs to the decision.
