# MQTT message reference

[Project overview](../README.md) · [Decision rules](architecture.md) · [Test broker setup](../SETUP.md#2-configure-a-test-broker)

The app, simulator and backend use JSON over MQTT with QoS 1. A subscriber may receive duplicates. The demo uses TLS on port 8883.

| Topic | Publisher | Subscriber |
| --- | --- | --- |
| `ambulance/{ambulance_id}/location` | Android app or simulator | Backend via `ambulance/+/location` |
| `junction/{junction_id}/command` | Backend | Test subscriber or external junction controller |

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

The topic identifies the junction. The command body contains only the action. The service does not subscribe to a junction heartbeat or status topic.
