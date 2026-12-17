# Manual checks for the LED model

These are **expected outcomes**. A passing pytest run does not verify Wi-Fi, broker delivery or the physical LEDs.

Use the [test broker and simulator setup](../SETUP.md). Start the backend without `--demo` and use the default SQLite seed for J1. Observe the backend log, the board's serial monitor at 115200 baud and the [MQTT topics](mqtt-protocol.md). Use a test subscriber for the message checks if no board is connected.

## Send a controlled update

Stop the simulator and any other publishers first. In a test MQTT client, publish this example to `ambulance/AMB01/location` at QoS 1 with **retain off**. It places a synthetic vehicle about 200 m north of the default J1, heading south at 10 m/s. The timestamp is illustrative. The engine uses its own clock for timeouts.

```json
{"ambulance_id":"AMB01","severity":"High","lat":12.9734,"long":77.5946,"speed":10,"altitude":920,"accuracy":5,"bearing":180,"timestamp":1767225600000}
```

Run each independent case from red with a fresh backend process and no active request. For a normal reset, stop the service with Ctrl+C while connected and check the board is red before restarting. Within a single run, a cleared pair must leave the 600 m radius to re-arm. Never retain a command.

| Case | Input or action | Expected observation |
| --- | --- | --- |
| 1. Normal approach | Run the simulator at 10 m/s from its default start. | After entering range, the pair becomes a candidate. At ETA ≤ 31 s, the service requests preemption. The board flashes yellow alongside red for 7 s, then shows green unless released earlier. Passing the junction leads to a release. |
| 2. Change speed | Repeat at 5 m/s and 15 m/s. | The calculated threshold distances are 155 m and 465 m. Discrete updates can cross the threshold between samples. |
| 3. Distance | Use latitude `12.9779`, about 700 m north. | Distance rejection. No command. |
| 4. Heading | Set `bearing` to `0` while north of J1. | Heading rejection. No command. |
| 5. Missing heading | Set `bearing` to `null`. | The engine skips this update. An existing timeout still runs. |
| 6. Elevation | Set altitude to `935` m for the 920 m seed. | The 15 m positive difference exceeds the 9 m limit. |
| 7. Stationary | Set speed to `0`. | An idle pair stays idle. A stationary candidate cannot trigger. |
| 8. Latching | Repeat the original 200 m update several times. | One accepted preempt publish for the approach. Count service decisions separately from possible MQTT redeliveries. |
| 9. GPS stops | Trigger once and stop sending updates while the service and broker remain connected. | The watchdog attempts release after 50 s from trigger. The board returns directly to red on receipt. |
| 10. Service exits | Press Ctrl+C during an active request. | The service attempts a release before disconnecting. If the service crashes instead, the board has its own 120 s cap from green entry. |
| 11. Connection loss | Disconnect the board from the test network during green. | When the firmware detects the loss it selects red. Network detection and blocking retries can delay the visible LED update. |
| 12. Reconnect | Restore the test network. | Check for `MQTT OK` and retained `online`. Test a fresh approach. Reconnection time depends on the network. |
| 13. Duplicate command | On an isolated broker with the backend stopped, send `{"action":"preempt"}` twice to `junction/J1/command`, then send `{"action":"release"}`. | A second preempt during warning or green does not restart the timer. Release selects red. |

Record the firmware version, test inputs, timestamps, observed messages and LED state for each run. A backend log confirms a local publish attempt. A broker capture and an observed LED transition answer different questions.
