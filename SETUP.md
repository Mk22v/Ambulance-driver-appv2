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

Use an isolated test broker with TLS on port 8883. The [message reference](docs/mqtt-protocol.md) describes all four topics. Keep this demonstration separate from live traffic equipment.

### HiveMQ Cloud

Create a test cluster, copy its hostname and issue username/password credentials for each role. Apply topic permissions at the broker. The repository does not provision accounts.

| Client | Publish | Subscribe |
| --- | --- | --- |
| Android or simulator using AMB01 | `ambulance/AMB01/location` | None |
| Service | `junction/J1/command` | `ambulance/+/location` |
| Board | `junction/J1/heartbeat`, `junction/J1/status` | `junction/J1/command` |
| Read-only observer | None | `junction/J1/+` and the selected test vehicle's location |

By default the simulator reads the same file as the service. For a separate account, copy `backend/.env.example` to `backend/.env.simulator`, enter the simulator credentials there and append `--env .env.simulator` to the simulator command below. Adjust topic permissions to match any other test IDs.

### Local Mosquitto on an isolated LAN

For a demo without Internet access, prepare the tools and dependencies first. Set up a [Mosquitto TLS listener](https://mosquitto.org/man/mosquitto-conf-5.html) on port 8883. Give it a local DNS name that resolves from each device and matches its certificate. Use a certificate chain trusted by the Python environment and by Android if you use the phone. An untrusted self-signed certificate or a plaintext listener on 1883 will not work with the Python clients as shipped.

Example broker settings, with paths on the broker host. Supply your own server certificate chain, private key, password file and access rules outside the repository. Restrict the listener to the lab network.

```conf
listener 8883
certfile /path/to/server-chain.pem
keyfile /path/to/server-key.pem
allow_anonymous false
password_file /path/to/mosquitto.passwd
acl_file /path/to/mosquitto.acl
```

Configure the accounts and topic permissions above, start Mosquitto with that configuration, then use its hostname in each client. A phone or board cannot reach the laptop through `localhost`. For a completely broker-free check use [pytest](#1-run-the-offline-tests).

### Local configuration files

From the repository root, create only the local files you need. These commands preserve existing settings.

```powershell
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (!(Test-Path mqtt-secrets.properties)) { Copy-Item mqtt-secrets.properties.example mqtt-secrets.properties }
$sketch = 'firmware/esp8266/junction_firmware'
if (!(Test-Path "$sketch/secrets.h")) { Copy-Item "$sketch/secrets.h.example" "$sketch/secrets.h" }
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

## 5. Set up the ESP8266 model

1. In Arduino IDE, install the [ESP8266 Arduino core](https://arduino-esp8266.readthedocs.io/en/latest/installing.html) and PubSubClient. Select **NodeMCU 1.0 (ESP-12E Module)**.
2. Open [junction_firmware.ino](firmware/esp8266/junction_firmware/junction_firmware.ino). In the adjacent ignored `secrets.h`, set `SECRET_WIFI_SSID`, `SECRET_WIFI_PASS`, `SECRET_MQTT_HOST`, `SECRET_MQTT_USER` and `SECRET_MQTT_PASS`. Use a 2.4 GHz test network and the board's own credentials. The sketch sets port 8883 and junction ID J1.
3. The sketch drives active-high LEDs on **D1 red, D2 yellow, D3 green**. Use current-limited LEDs and a common ground on the bench. The pins here follow the supplied sketch.
4. Verify the sketch, upload to the board and open the serial monitor at 115200 baud. Look for `WiFi OK` and `MQTT OK`. Check the retained `online` message on `junction/J1/status` and the periodic `junction/J1/heartbeat` messages.

The board calls `setInsecure()`, which skips broker certificate verification. Use only isolated test credentials. Never publish the resulting firmware binary or local header.

## 6. Replay mock GPS on Android

Stop the Python simulator first. On a test phone select a mock-location provider such as GPS Joystick in developer options. With the default J1, replay a southbound route from north of 12.9716° N along 77.5946° E, continuing past the junction. Start outside 600 m and move at 10 m/s for the example in the README. Use a compatible altitude or omit it. Choose a test ID, severity and hospital in the app and start the journey.

Check that the phone reports movement and that the location topic carries a numeric southbound bearing near 180°. Watch the service log and command topic. Once the route has passed J1, end the journey and turn off mock locations. The [manual checks](docs/manual-tests.md) cover repeat runs and disconnections.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| App keeps queuing updates | Verify the Android credentials and TLS port, then rebuild. Check the broker's publish permissions. |
| Service cannot connect | Check `backend/.env`, shell overrides and broker access. Run only one service with the default client ID. |
| Locations arrive without a command | Check bearing, speed, junction coordinates and ETA against the [decision rules](docs/architecture.md). A stationary emulator may provide no bearing. |
| Location stays blank | Check device location settings and app permissions. Supply a simulated route on an emulator. |
