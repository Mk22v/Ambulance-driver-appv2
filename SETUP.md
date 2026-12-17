# Run the ambulance prototype

The commands below use PowerShell on Windows. On macOS or Linux, use `python3` to create the environment, `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`, and `./gradlew` in place of `.\gradlew.bat`.

## 1. Run the offline tests

Start with Python 3.11 or newer. For a fresh checkout, run the following commands. If you already have the project, open its root directory and skip the clone.

```powershell
git clone https://github.com/Mk22v/IoT-Based-Predictive-Traffic-Signal-Preemption-for-Emergency-Vehicles.git
cd IoT-Based-Predictive-Traffic-Signal-Preemption-for-Emergency-Vehicles
```

From the project root, install the backend dependencies and run the tests. Skip environment creation if you already have a working `backend/.venv`.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The tests use a mock publisher and a simulated clock. They need no broker, credentials, phone or junction controller.

## 2. Configure a test broker

Use an isolated MQTT broker with TLS on port 8883. The backend subscribes to `ambulance/+/location` and publishes to `junction/{junction_id}/command`. The simulator and app need permission to publish locations. See the [message reference](docs/mqtt-protocol.md).

From the repository root, create only the local files you need. These commands preserve existing settings.

```powershell
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (!(Test-Path mqtt-secrets.properties)) { Copy-Item mqtt-secrets.properties.example mqtt-secrets.properties }
```

| Setting | Backend and simulator in `backend/.env` | Android in `mqtt-secrets.properties` |
| --- | --- | --- |
| Broker hostname without a URL scheme | `MQTT_HOST` | `mqtt.host` |
| TLS port | `MQTT_PORT` | `mqtt.port` |
| Broker username | `MQTT_USERNAME` | `mqtt.username` |
| Broker password | `MQTT_PASSWORD` | `mqtt.password` |

Edit the local copies only. Keep the tracked `.example` files as placeholders. The simulator uses the backend configuration, so its account needs permission to publish test locations. Existing environment variables take precedence over `backend/.env`.

**Android embeds the broker values in the APK at build time.** Use restricted test credentials. Keep APKs and location logs private. Rebuild the app after changing its broker settings.

## 3. Simulate a journey

Open two terminals in the repository root. In the first, start the service.

```powershell
cd backend
.\.venv\Scripts\python.exe main.py
```

Wait for `Subscribed ambulance/+/location QoS 1`. The service creates `backend/junctions.db` with sample junction `J1` on first use. Leave the default database path in place for this demo.

In the second terminal, start the simulator.

```powershell
cd backend
.\.venv\Scripts\python.exe simulate_ambulance.py --speed 10 --amb-id AMB01
```

With the sample settings, expect a `TRIGGERED` log around 40 seconds after the first update, then `CLEARED` near the crossing at about 70 seconds. To inspect the messages directly, subscribe to `junction/J1/command` on the test broker before starting the simulator.

Stop the service with **Ctrl+C**. For a repeat run, let the simulated vehicle leave the 600 m radius or restart the service.

## 4. Run the Android app

Use Android Studio with JDK 17 and Android SDK Platform 35. Choose a device or emulator running API 26 or later with Google Play services and location enabled.

1. Open the repository root, sync Gradle and run the `app` module. The wrapper downloads Gradle 8.14.5 on first use.
2. Enter a test ambulance ID such as `AMB02`, a test username and a dummy password. The form checks for nonempty fields locally. Keep broker credentials out of this form.
3. Choose a severity and a sample hospital, then start the journey. Grant the requested location, notification and background location permissions where prompted.
4. Check the journey screen for MQTT status, coordinates, timestamp and queued messages. To inspect the telemetry, subscribe to `ambulance/AMB02/location`.

For a command-line installation on a connected test device, run these commands from the repository root.

```powershell
.\gradlew.bat assembleDebug
.\gradlew.bat installDebug
```

## Troubleshooting

| Symptom | Check |
| --- | --- |
| App keeps queuing updates | Verify the Android credentials and TLS port, then rebuild. Check the broker's publish permissions. |
| Service cannot connect | Check `backend/.env`, shell overrides and broker access. Run only one service with the default client ID. |
| Locations arrive without a command | Check bearing, speed, junction coordinates and ETA against the [decision rules](docs/architecture.md). A stationary emulator may provide no bearing. |
| Location stays blank | Check device location settings and app permissions. Supply a simulated route on an emulator. |
