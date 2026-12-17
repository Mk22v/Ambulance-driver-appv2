# Project context

**SJB Institute of Technology, Bengaluru** · Department of Information Science and Engineering · Batch B6

Karthik G, Kiran R, Lohith H S and Mohan Kumar V worked on this project under the guidance of Prof. Poornima M.

These notes connect the [review slides](final-presentation.pptx) with the Kotlin, Python and ESP8266 sources. The [implementation comparison](../README.md#prototype-versus-proposed-design) identifies which features are present here.

## Research question

How early should a junction receive a priority request when the ambulance can report its position but the junction has no queue sensors? An early request can interrupt cross traffic unnecessarily. A late one can leave the ambulance behind a queue. The project explores timing a request from the estimated arrival time without requiring the driver to follow a prescribed route.

The proposed design uses a time-of-day lookup to estimate queue clearance when sensors are unavailable. The bench prototype uses a fixed allowance.

## What the bench demonstrates

The team used GPS Joystick to replay an approach indoors. The Android app published the position through HiveMQ Cloud. A Python process compared it with a sample junction in SQLite and sent commands to a NodeMCU ESP8266. LEDs on a scale model represented the signal. The cardboard road supplies a visual reference. The position data comes from the phone or [simulator](../backend/simulate_ambulance.py).

The backend reserves 7 seconds for switching, assumes 20 seconds for queue clearance and adds a 4-second margin. These are prototype settings. No queue is measured. At 10 m/s a 31-second window corresponds to 310 m. At other speeds the distance changes. The Python service starts a separate 50-second timeout when it accepts the trigger for publication.

## Which version is in this repository?

| Review topic | Behavior in the supplied source |
| --- | --- |
| LED pins and recovery | The [sketch](../firmware/esp8266/junction_firmware/junction_firmware.ino) uses D1 red, D2 yellow and D3 green. Release or detected connection loss selects red directly. There is no solid-yellow exit phase. |
| Independent timers | The board's local cap is 120 seconds **from entry into green**. The service's 50-second timer starts earlier, when it triggers. A normal shutdown attempts release. A crashed process cannot guarantee a final message. |
| Re-arming | A cleared pair must move beyond the 600 m radius before another approach. There is no 15-second cooldown. |
| Mock locations | The [payload](../app/src/main/java/com/ambulance/driver/data/LocationPayload.kt) includes accuracy, but has no mock flag. Demo mode changes the speed threshold. It does not authenticate GPS data. |
| Ending a trip | In the [journey screen](../app/src/main/java/com/ambulance/driver/ui/JourneyFragment.kt), Back asks for confirmation. End Journey stops the service directly. Neither sends a journey-end message. |
| Device feedback | The board publishes heartbeat and availability on separate topics. The service subscribes only to locations. |
| Simultaneous requests | The engine stores each ambulance–junction pair separately. There is no arbitration between pairs, and a release names only the junction. Use one vehicle per demo. |

## Evidence and next steps

The [manual checks](manual-tests.md) are reproducible scenarios with expected outcomes. The [automated tests](../backend/tests/test_engine.py) exercise the decision logic with a fake clock and mock publisher. The screenshots document selected messages and displays. They cannot establish timing guarantees, traffic effects or real-road performance.

Future work includes calibrating queue and detour estimates, validating location freshness and plausibility, handling conflicting requests and verifying broker identity on the board. An actual controller interface would require independent evaluation of conflict handling, protected turns, pedestrian phases and recovery. Keep the current setup on an isolated bench.
