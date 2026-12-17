# IoT-Based Predictive Traffic Signal Preemption for Emergency Vehicles

An Android app streams an ambulance’s GPS updates over MQTT, a Python service predicts arrival at a junction, and an ESP8266 demonstrates signal priority on a three-LED model.

**[Quick start](#quick-start)** · [Setup guide](SETUP.md) · [MQTT messages](docs/mqtt-protocol.md) · [Final presentation](docs/final-presentation.pptx)

![A red LED on the model junction, with the ESP8266 and breadboard beside the approach road](docs/images/hardware-prototype.jpg)

*Bench prototype by Batch B6, Department of Information Science and Engineering, SJB Institute of Technology, Bengaluru.* The team used mock GPS and a scale model. This repository has no interface to a live traffic controller. Keep tests on an isolated network.

## Quick start

Run a simulated approach with **Python and a test MQTT broker**. You can watch the decisions in two terminals without a phone or board. These PowerShell commands assume a fresh clone. For an existing checkout, [preserve your local settings](SETUP.md#local-configuration-files).

```powershell
git clone https://github.com/Mk22v/IoT-Based-Predictive-Traffic-Signal-Preemption-for-Emergency-Vehicles.git
cd IoT-Based-Predictive-Traffic-Signal-Preemption-for-Emergency-Vehicles

Copy-Item backend/.env.example backend/.env
Copy-Item mqtt-secrets.properties.example mqtt-secrets.properties
$sketch = 'firmware/esp8266/junction_firmware'
Copy-Item "$sketch/secrets.h.example" "$sketch/secrets.h"

cd backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For the simulator, fill in **only** `backend/.env` with the [test broker settings](SETUP.md#2-configure-a-test-broker). The two Python processes share that account by default. It needs permission to publish and subscribe to locations and to publish junction commands. Leave the other two files as placeholders until you use the phone or board.

**Terminal 1** · Start the service from `backend/` and wait for the subscription message.

```powershell
.\.venv\Scripts\python.exe main.py
```

**Terminal 2** · Start in the cloned repository root.

```powershell
cd backend
.\.venv\Scripts\python.exe simulate_ambulance.py --speed 10 --amb-id AMB01
```

Watch for `TRIGGERED` and then `CLEARED` in the first terminal. To see the commands, subscribe to `junction/J1/command` before starting the simulator. **No broker available?** Run `.\.venv\Scripts\python.exe -m pytest` from `backend/` instead.

## How it works

1. **Track the approach.** The app requests a location every four seconds and queues failed publishes. The simulator can publish the same [location payload](docs/mqtt-protocol.md#location-update).
2. **Estimate arrival.** The service checks distance, elevation, speed and bearing against junctions loaded from SQLite. For an eligible moving vehicle, ETA equals straight-line distance divided by reported speed.
3. **Request priority.** The trigger window is **31 seconds**. It allows 7 seconds for switching, assumes 20 seconds for queue clearance and adds a 4-second margin. At 10 m/s the threshold is 310 m. An accepted `preempt` publish latches the decision for that approach.
4. **Show and release.** The ESP8266 keeps red lit while yellow flashes for 7 seconds, then shows green. The service attempts `release` on departure, a heading mismatch or a 50-second timeout. The board returns directly to red on release or detected connection loss. Its own 120-second limit starts when green begins.

See the [decision rules and state diagram](docs/architecture.md) for the exact filters and timers.

<details>
<summary>Architecture diagram from the proposed design</summary>

![Proposed cloud architecture with Android, MQTT, a decision service, PostGIS and an ESP32 junction controller](docs/images/architecture.png)

The diagram shows a target design. The running model uses SQLite and an ESP8266. It sends heartbeats and availability on separate topics. The Python service consumes only locations. See the [comparison](#prototype-versus-proposed-design).

</details>

## Screenshots and hardware

| Driver login | Trip setup | Journey in progress |
| --- | --- | --- |
| ![Login with test ambulance ID](docs/images/app-login.png) | ![Severity and sample destination selection](docs/images/app-trip-setup.png) | ![Live speed, GPS accuracy, MQTT status and queue count](docs/images/app-journey.png) |

| Model junction | What the broker received |
| --- | --- |
| <img src="docs/images/model-junction.jpg" width="310" alt="Scale road, hospital, cars, breadboard and traffic light"> | A red heartbeat and a location update appear in the first capture. The second shows a green heartbeat followed by a release command. <br><br> ![HiveMQ location and red heartbeats](docs/images/hivemq-messages.png) <br><br> ![Green heartbeat and release command for J1](docs/images/junction-release.png) |

**What caused the trigger?** In this console capture, ETA fell from 33 to 29 seconds. At 324 m and 11.3 m/s, the update crossed the 31-second threshold and the service published `preempt` for J1.

![Backend console showing ETA values and a preempt publish for AMB01](docs/images/backend-console.png)

The captures show selected moments from the team's demonstrations. Account details and precise coordinates have been removed.

## Repository layout

| Path | Contents |
| --- | --- |
| [app/](app/) | Kotlin app, trip screens, foreground tracking and MQTT publisher |
| [backend/](backend/) | Python decision engine, SQLite junction data setup, simulator and tests |
| [firmware/esp8266/junction_firmware/](firmware/esp8266/junction_firmware/) | NodeMCU sketch and example configuration |
| [docs/](docs/) | [Project context](docs/project_context.md), protocol, manual checks, images and slides |
| [gradle/](gradle/) | Gradle wrapper files. Open the repository root in Android Studio. |

## Component setup

| Component | What to configure |
| --- | --- |
| [Broker](SETUP.md#2-configure-a-test-broker) | HiveMQ Cloud with TLS on 8883, or [local Mosquitto](SETUP.md#local-mosquitto-on-an-isolated-lan) with a trusted TLS certificate for a LAN demo. |
| [Backend](backend/README.md) | Set credentials in `backend/.env`. First run seeds J1. The optional `--demo` flag lowers the entry speed threshold from 1.5 to 0.5 m/s. |
| [Android](SETUP.md#4-run-the-android-app) | Set `mqtt-secrets.properties` before building for MQTT. Use SDK 35 and a device with Google Play services. Broker credentials are embedded in the APK. |
| [ESP8266](SETUP.md#5-set-up-the-esp8266-model) | Configure 2.4 GHz Wi-Fi and broker credentials in the adjacent `secrets.h`. Use PubSubClient and the ESP8266 Arduino core. LED outputs are D1 red, D2 yellow and D3 green. |

Keep all three local settings files private. Use test credentials and keep compiled binaries out of Git.

## Mock GPS demo and manual tests

Stop the simulator, select GPS Joystick as the mock provider on a test phone and [replay an approach through J1](SETUP.md#6-replay-mock-gps-on-android). Choose a severity and hospital, then start the journey. Check for nonzero speed and a numeric bearing in the location messages. Watch the console, broker and LEDs separately.

The [manual test cases](docs/manual-tests.md) cover approaches at different speeds, out-of-range and stationary vehicles, heading and altitude rejection, duplicate commands, GPS dropout, shutdown and reconnection. They list expected outcomes for repeatable bench checks.

## Verified build and test results

| Check | Verified result |
| --- | --- |
| Android · `.\gradlew.bat assembleDebug` | **Passed** on Windows with JDK 21 and Gradle 8.14.5. APK signature verified. |
| Backend · `python -m pytest` | **17 passed, 0 failed** with Python 3.14.6 and pytest 9.2.0. The tests use a mock publisher. |
| ESP8266 · NodeMCU 1.0 | **Compiled** with PlatformIO, ESP8266 Arduino core 3.1.2, PubSubClient 2.8 and the example header. |

The Android and Python checks ran in a [fresh clone](https://github.com/Mk22v/IoT-Based-Predictive-Traffic-Signal-Preemption-for-Emergency-Vehicles/commit/c63dab9a1bead87d197ce59864fbd33c34f3cccc) without MQTT credentials. After a download timeout, the Android build used a local Gradle ZIP matching the pinned SHA-256 checksum. The firmware check used a separate temporary build. These checks did not exercise a live broker, phone or board.

## Prototype versus proposed design

The [review slides](docs/final-presentation.pptx) include expected test outcomes. The table distinguishes what the checked-in code does today from the proposed design.

| Area | Prototype in this repository | Proposed design |
| --- | --- | --- |
| Junction selection | SQLite, fixed 600 m radius | PostGIS, speed-dependent radius of 600–1,200 m |
| Arrival estimate | Direct distance divided by positive reported speed | Detour factor near 1.3 and smoothed speed with a 3 m/s floor |
| Queue and margin | Fixed 20 s queue and 4 s margin | Time-of-day lookup and accuracy-dependent margin |
| Signal feedback | Heartbeats visible to observers only | Phase and remaining time inform whether priority is needed |
| GPS checks | Uses reported bearing and accuracy. No mock flag or stale-message filter. | Plausibility checks, rate limits and stale GPS handling |
| Dispatch and conflicts | Driver selects severity. No arbitration between vehicles. | Dispatcher assigns severity. Requests ranked by severity and ETA. |
| Release | Distance increases beyond the accuracy margin, heading fails or 50 s elapse | Adaptive hold, consecutive distance increases, stale GPS and a longer cap |
| Trust | Local form checks for nonempty fields. Broker login, unsigned commands and skipped board certificate verification. | Per-vehicle client certificates, topic permissions, signed commands and replay checks |
| Junction | ESP8266 drives model LEDs | ESP32-class device requests priority from an existing controller |

## Limitations

The service keeps state in memory and can process delayed location updates after a reconnect. The sketch matches command text by substring. The board reports red during the warning, and a broker publish cannot confirm a physical change. Use one simulated vehicle at a time. The model has no pedestrian phases, protected turns or road deployment validation.

## Future work

Calibrate arrival and queue estimates against measured data, check location freshness, validate broker certificates on the board and authenticate commands. Evaluate competing requests and controller feedback in simulation before considering a supervised trial.

## License

[MIT](LICENSE)
