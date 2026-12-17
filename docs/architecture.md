# How the prototype decides when to request priority

[Project overview](../README.md) · [MQTT messages](mqtt-protocol.md) · [Run the simulator](../SETUP.md#3-simulate-a-journey)

## From the phone to the service

1. The [Android foreground service](../app/src/main/java/com/ambulance/driver/location/LocationForegroundService.kt) requests high-accuracy location updates at a target interval of four seconds. Actual timing depends on the device.
2. The [publisher](../app/src/main/java/com/ambulance/driver/mqtt/MqttPublisher.kt) sends each update to the broker. Failed publishes enter a local file queue for replay after reconnecting. The [simulator](../backend/simulate_ambulance.py) can supply the same message format.
3. The Python service loads junctions from SQLite at startup. For each parsed update, the [engine](../backend/engine.py) compares the vehicle with each junction and tracks the pair in memory.

## Worked example

At 10 m/s, a vehicle 500 m away has an estimated arrival time of 50 seconds. If the approach passes the checks below, the engine marks it as a candidate. At 310 m the estimate drops to 31 seconds, and the service attempts to publish `preempt`.

The **31-second window** combines 7 seconds for switching, a fixed 20-second queue estimate and a 4-second margin. Distance is the direct geographic distance to the junction. The engine uses neither a road route nor a live queue measurement.

## Approach checks

| Input | Rule for a new approach |
| --- | --- |
| Distance | Within 600 m of the junction |
| Altitude | At most 9 m above the junction when altitude is available |
| Speed | At least 1.5 m/s, or 0.5 m/s in demo mode |
| Bearing | Within 25° of the direction to the junction and inside a configured approach range |

A missing bearing skips the approach calculation. An existing candidate can slow below the entry threshold, but a speed of zero never triggers a command. Severity travels in the message and does not affect this calculation.

## State transitions

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> CANDIDATE: Valid approach outside window
    IDLE --> TRIGGERED: Already in window and publish accepted
    CANDIDATE --> TRIGGERED: In window and publish accepted
    CANDIDATE --> IDLE: Approach rejected
    TRIGGERED --> CLEARED: Release
    CLEARED --> IDLE: Beyond 600 m
```

After triggering, the service attempts a release when the heading no longer matches or the distance increases from the closest point by more than the reported accuracy. It uses 10 m when accuracy is missing. A watchdog checks for a 50-second timeout even if updates stop. Shutdown also attempts to release active requests.

## Limits of the demonstration

The MQTT client can accept a publish without confirmation from the junction. A disconnection can delay a release. The service does not monitor hardware status, filter replayed updates by age or arbitrate between multiple vehicles at one junction. Keep demonstrations isolated from live equipment.
