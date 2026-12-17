from __future__ import annotations

import json

from config import DEFAULT_ACCURACY_M, MAX_HOLD_S, RADIUS_M, T_EFF
from engine import PairState, PreemptionEngine
from geometry import heading_in_range, matched_arm_index, offset_latlon
from junctions import Junction
from models import LocationUpdate, parse_location
from mqtt_service import command_payload


J1 = Junction(
    junction_id="J1",
    name="EDIT ME - test",
    latitude=12.9716,
    longitude=77.5946,
    elevation=920.0,
    approach_bearings=[[315, 45], [45, 135], [135, 225], [225, 315]],
)


class FakeClock:
    def __init__(self, t: float = 1_000_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class MockMqttClient:
    """Stand-in for the HiveMQ publisher used by the engine."""

    def __init__(self) -> None:
        self.published: list[dict] = []
        self.connected = True

    def publish_command(self, junction_id: str, action: str) -> bool:
        if not self.connected:
            return False
        self.published.append(
            {
                "topic": f"junction/{junction_id}/command",
                "payload": command_payload(action),
                "qos": 1,
            }
        )
        return True

    def actions(self) -> list[str]:
        return [item["payload"] for item in self.published]


def make_engine(mqtt: MockMqttClient | None = None, clock: FakeClock | None = None):
    mqtt = mqtt or MockMqttClient()
    clock = clock or FakeClock()
    engine = PreemptionEngine([J1], mqtt, clock=clock, connected=lambda: mqtt.connected)
    return engine, mqtt, clock


def loc(
    north_m: float,
    *,
    speed: float = 10.0,
    bearing: float | None = 180.0,
    altitude: float | None = 920.0,
    accuracy: float | None = 5.0,
    ambulance_id: str = "AMB01",
) -> LocationUpdate:
    lat, lon = offset_latlon(J1.latitude, J1.longitude, east_m=0.0, north_m=north_m)
    return LocationUpdate(
        ambulance_id=ambulance_id,
        severity="High",
        lat=lat,
        longitude=lon,
        speed=speed,
        altitude=altitude,
        accuracy=accuracy,
        bearing=bearing,
        timestamp=1,
    )


def test_command_payload_has_no_spaces():
    assert command_payload("preempt") == '{"action":"preempt"}'
    assert command_payload("release") == '{"action":"release"}'


def test_parse_ignores_malformed_json():
    assert parse_location("ambulance/AMB01/location", b"{not json") is None
    assert parse_location("ambulance/AMB01/location", b"[]") is None
    parsed = parse_location(
        "ambulance/AMB01/location",
        json.dumps(
            {
                "ambulance_id": "AMB01",
                "severity": "Low",
                "lat": 1.0,
                "long": 2.0,
                "speed": 3.0,
                "altitude": None,
                "accuracy": None,
                "bearing": None,
                "timestamp": 9,
            }
        ),
    )
    assert parsed is not None
    assert parsed.longitude == 2.0
    assert parsed.altitude is None
    assert parsed.bearing is None
    assert parsed.accuracy is None


def test_reject_distance():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=RADIUS_M + 50))
    assert engine.pair("AMB01", "J1").state == PairState.IDLE
    assert mqtt.published == []


def test_reject_elevation():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=200, altitude=J1.elevation + 10))
    assert engine.pair("AMB01", "J1").state == PairState.IDLE
    assert mqtt.published == []


def test_reject_speed_when_idle():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=200, speed=1.0))
    assert engine.pair("AMB01", "J1").state == PairState.IDLE
    assert mqtt.published == []


def test_reject_bearing():
    engine, mqtt, _ = make_engine()
    # North of the junction but heading north (away from it).
    engine.handle_location(loc(north_m=200, bearing=0.0))
    assert engine.pair("AMB01", "J1").state == PairState.IDLE
    assert mqtt.published == []


def test_null_altitude_skips_elevation_filter():
    engine, mqtt, _ = make_engine()
    # Would fail elevation if 2000 m were applied; null means skip that filter.
    engine.handle_location(loc(north_m=400, speed=10.0, altitude=None))
    assert engine.pair("AMB01", "J1").state == PairState.CANDIDATE
    assert mqtt.published == []


def test_null_bearing_leaves_state_unchanged():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=400, speed=10.0))
    assert engine.pair("AMB01", "J1").state == PairState.CANDIDATE
    engine.handle_location(loc(north_m=390, speed=10.0, bearing=None))
    assert engine.pair("AMB01", "J1").state == PairState.CANDIDATE
    assert mqtt.published == []


def test_speed_zero_never_triggers():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=400, speed=10.0))
    assert engine.pair("AMB01", "J1").state == PairState.CANDIDATE
    engine.handle_location(loc(north_m=50, speed=0.0))
    assert engine.pair("AMB01", "J1").state == PairState.CANDIDATE
    assert mqtt.published == []


def test_candidate_then_trigger_and_preempt_once():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=400, speed=10.0))  # ETA 40 > 31
    assert engine.pair("AMB01", "J1").state == PairState.CANDIDATE
    engine.handle_location(loc(north_m=240, speed=8.2))  # ETA ~29 <= 31
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    engine.handle_location(loc(north_m=200, speed=8.2))
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    preempts = [p for p in mqtt.published if p["payload"] == '{"action":"preempt"}']
    assert len(preempts) == 1
    assert preempts[0]["topic"] == "junction/J1/command"
    assert preempts[0]["qos"] == 1


def test_release_fires_exactly_once_when_distance_increases():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=200, speed=10.0, accuracy=5.0))
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    # Move away by more than accuracy vs closest (~200 m).
    engine.handle_location(loc(north_m=220, speed=10.0, accuracy=5.0))
    assert engine.pair("AMB01", "J1").state == PairState.CLEARED
    engine.handle_location(loc(north_m=250, speed=10.0, accuracy=5.0))
    releases = [p for p in mqtt.published if p["payload"] == '{"action":"release"}']
    assert len(releases) == 1


def test_null_accuracy_uses_default_jitter_margin():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=200, speed=10.0, accuracy=None))
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    # Within DEFAULT_ACCURACY_M of closest: still TRIGGERED.
    engine.handle_location(loc(north_m=200 + DEFAULT_ACCURACY_M - 1, speed=10.0, accuracy=None))
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    engine.handle_location(loc(north_m=200 + DEFAULT_ACCURACY_M + 5, speed=10.0, accuracy=None))
    assert engine.pair("AMB01", "J1").state == PairState.CLEARED


def test_max_hold_timeout_via_watchdog():
    clock = FakeClock()
    engine, mqtt, _ = make_engine(clock=clock)
    engine.handle_location(loc(north_m=200, speed=10.0))
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    clock.t += MAX_HOLD_S - 1
    engine.check_timeouts()
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    clock.t += 1
    engine.check_timeouts()
    assert engine.pair("AMB01", "J1").state == PairState.CLEARED
    assert mqtt.actions().count('{"action":"release"}') == 1


def test_rearm_only_after_leaving_radius():
    engine, mqtt, _ = make_engine()
    engine.handle_location(loc(north_m=200, speed=10.0, accuracy=5.0))
    engine.handle_location(loc(north_m=230, speed=10.0, accuracy=5.0))
    assert engine.pair("AMB01", "J1").state == PairState.CLEARED
    # Still inside radius: ignored, no second preempt.
    engine.handle_location(loc(north_m=180, speed=10.0, accuracy=5.0))
    assert engine.pair("AMB01", "J1").state == PairState.CLEARED
    assert mqtt.actions().count('{"action":"preempt"}') == 1
    # Beyond radius: re-arm to IDLE.
    engine.handle_location(loc(north_m=RADIUS_M + 20, speed=10.0, accuracy=5.0))
    assert engine.pair("AMB01", "J1").state == PairState.IDLE
    engine.handle_location(loc(north_m=200, speed=10.0, accuracy=5.0))
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    assert mqtt.actions().count('{"action":"preempt"}') == 2


def test_disconnected_does_not_change_to_triggered():
    engine, mqtt, _ = make_engine()
    mqtt.connected = False
    engine.handle_location(loc(north_m=200, speed=10.0))
    assert engine.pair("AMB01", "J1").state != PairState.TRIGGERED
    assert mqtt.published == []
    mqtt.connected = True
    engine.handle_location(loc(north_m=200, speed=10.0))
    assert engine.pair("AMB01", "J1").state == PairState.TRIGGERED
    assert mqtt.actions() == ['{"action":"preempt"}']


def test_wraparound_approach_arm():
    assert heading_in_range(350, 315, 45)
    assert heading_in_range(10, 315, 45)
    assert not heading_in_range(90, 315, 45)
    assert matched_arm_index(350, J1.approach_bearings) == 1
    assert matched_arm_index(180, J1.approach_bearings) == 3


def test_t_eff_constant():
    assert T_EFF == 31
