# Python preemption service

[Setup and simulator walkthrough](../SETUP.md) · [Decision rules](../docs/architecture.md) · [MQTT messages](../docs/mqtt-protocol.md)

The service loads junctions from SQLite at startup and tracks each ambulance–junction pair in memory. It uses Paho MQTT to receive locations and publish commands through a TLS broker.

## Commands

Run these commands from `backend/` with the Python environment from the [setup guide](../SETUP.md) activated. In PowerShell, you can also replace `python` with `.\.venv\Scripts\python.exe`.

| Command | Purpose |
| --- | --- |
| `python -m pytest -q` | Run the engine and message tests offline. |
| `python main.py` | Start the service with the default configuration. |
| `python main.py --demo` | Lower the initial speed threshold from 1.5 to 0.5 m/s for a walking demo. |
| `python simulate_ambulance.py --speed 10 --amb-id AMB01 --interval 1` | Publish a synthetic southbound journey past J1 once per second. |

The service and simulator both accept `--env PATH`. Shell variables override file values. Set `DEMO_MODE=1` to enable the lower speed threshold without the flag.

## Junction data

[junctions.py](junctions.py) seeds J1 with placeholder coordinates in Bengaluru. The simulator uses the default `backend/junctions.db`. The service also supports a `JUNCTIONS_DB` override, so check that both processes are using the same data when testing.

To **overwrite** J1 coordinates in a test database, run `python main.py --set-j1 LAT LON [ELEV]` with decimal degrees and optional elevation in metres. Omitting elevation keeps the stored value. The command exits after the update. Restart the service to reload the junctions.

## Code guide

| File | Role |
| --- | --- |
| [main.py](main.py) | Startup, command-line options and shutdown |
| [config.py](config.py) | Broker settings, timing and distance thresholds |
| [mqtt_service.py](mqtt_service.py) | TLS connection, subscriptions, command publishing and timeout checks |
| [models.py](models.py) | Location parsing and validation |
| [engine.py](engine.py) | State transitions and command decisions |
| [geometry.py](geometry.py) | Distance, heading and approach ranges |
| [queue_estimate.py](queue_estimate.py) | Fixed 20-second queue estimate used in the trigger window |
