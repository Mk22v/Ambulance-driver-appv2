# IoT-Based Predictive Traffic Signal Preemption for Emergency Vehicles

An Android app and a Python service for a traffic signal preemption prototype. The app streams an ambulance's position over MQTT. The service estimates when the ambulance will reach a junction and publishes a request for priority, followed by a request to release it.

**[Run the demo](SETUP.md)** · [How decisions work](docs/architecture.md) · [MQTT messages](docs/mqtt-protocol.md) · [Backend reference](backend/README.md)

```mermaid
flowchart LR
    App[Android app] -->|GPS updates| Broker[MQTT broker]
    Sim[Python simulator] -->|Test updates| Broker
    Broker -->|Locations| Engine[Python service]
    DB[(SQLite junctions)] --> Engine
    Engine -->|preempt or release| Broker
    Broker -->|Commands| Observer[Test subscriber]
```

## Try a simulated journey

You can run the full message flow with a test broker and two terminals. No phone or junction hardware is required. The simulator starts 700 m north of the sample junction and travels south at 10 m/s. Watch the service request priority around 310 m from the junction and release it as the vehicle passes.

For a broker-free check, follow the [offline test instructions](SETUP.md#1-run-the-offline-tests).

## Verified build and test results

Both checks passed on Windows from a fresh clone of [`951b398`](https://github.com/Mk22v/IoT-Based-Predictive-Traffic-Signal-Preemption-for-Emergency-Vehicles/commit/c63dab9a1bead87d197ce59864fbd33c34f3cccc) without MQTT credentials.

| Check | Command | Result |
| --- | --- | --- |
| Android debug build | `.\gradlew.bat assembleDebug` from the repository root | **Build passed** with JDK 21 and Gradle 8.14.5. The APK signature also verified. |
| Backend tests | `python -m pytest` from `backend/` | **17 passed, 0 failed** in a fresh Python 3.14.6 environment with pytest 9.2.0. |

The Gradle download timed out, so the build used a local ZIP that matched the wrapper's pinned SHA-256 checksum. These checks did not cover live MQTT connectivity or operation on a physical device.

## What's in this repository

| Component | Responsibilities | Technology |
| --- | --- | --- |
| [Driver app](app/) | Select a hospital and severity, track a journey, display connectivity and queue offline updates | Kotlin, Android foreground service, Google Play services, HiveMQ client |
| [Preemption service](backend/) | Compare position and heading with junction data, estimate arrival and publish commands | Python, Paho MQTT, SQLite |
| [Simulator](backend/simulate_ambulance.py) and [tests](backend/tests/) | Reproduce an approach and check the decision rules without driving | Python, pytest |

Open the **repository root** in Android Studio. The Gradle project and the Python service share this repository and run independently.

## Prototype scope

This college capstone demonstrates messaging and decision logic on an isolated test broker. The login screen checks for nonempty fields locally. Junction firmware is external, and the service cannot confirm a physical signal change. Use synthetic data for demonstrations and keep the broker isolated from live traffic equipment.

## License

[MIT](LICENSE)
