# Ambulance preemption backend (prototype)

Python service that listens to the Android app’s location topic, decides when an ambulance is approaching a junction, and publishes **exactly** `{"action":"preempt"}` or `{"action":"release"}` to `junction/{junction_id}/command`.

It does not change the Android app or the ESP8266 firmware. It does not subscribe to junction heartbeats or status.

## Stack

- Python 3
- paho-mqtt (2.x `CallbackAPIVersion.VERSION2`, with 1.x fallback)
- HiveMQ Cloud, TLS port 8883, username/password
- SQLite (`junctions` table)

## Windows setup

In Command Prompt or PowerShell, from this `backend` folder:

```bat
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` with the same HiveMQ Cloud host/user/password the Android app uses (`mqtt-secrets.properties`). Never commit `.env`.

## Seed junction J1

First run creates `junctions.db` and seeds **J1** with placeholder Bengaluru coordinates (`EDIT ME - Bengaluru placeholder`). Point it at your real junction before a field test:

```bat
python main.py --set-j1 12.9716 77.5946 920
```

Arguments are `LAT LON [ELEV]`. Elevation defaults to the current stored value.

## Run the backend

```bat
python main.py
```

Walking demo (lowers `MIN_SPEED_MS` to 0.5):

```bat
python main.py --demo
```

or set `DEMO_MODE=1` in `.env`. Startup prints the active constants, including `T_EFF = 31`.

Stop with Ctrl+C. The process sends `release` for every still-triggered junction before exit.

## Simulator (no walking required)

In a second terminal, with the same venv and `.env`:

```bat
python simulate_ambulance.py --speed 10 --amb-id AMB01
```

Publishes the Android payload (`long` not `lon`, nulls as JSON null) to `ambulance/{id}/location` QoS 1. Starts about 700 m north of J1, drives south through the junction, and continues.

## Tests

```bat
pytest
```

## Topics (fixed)

| Direction | Topic | Payload |
| --- | --- | --- |
| App → broker | `ambulance/{ambulance_id}/location` | See Android `LocationPayload` |
| Backend → ESP | `junction/{junction_id}/command` | `{"action":"preempt"}` or `{"action":"release"}` |

Heartbeat/status topics exist on the ESP but are unused in this version.
