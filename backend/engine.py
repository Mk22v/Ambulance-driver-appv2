"""Per-(ambulance, junction) preemption state machine."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional, Protocol

from config import (
    BEARING_TOL_DEG,
    DEFAULT_ACCURACY_M,
    ELEV_MAX_M,
    MAX_HOLD_S,
    RADIUS_M,
    min_speed_ms,
)
from geometry import angular_diff_deg, bearing_deg, haversine_m, matched_arm_index
from junctions import Junction
from models import LocationUpdate
from queue_estimate import t_eff_seconds


class PairState(str, Enum):
    IDLE = "IDLE"
    CANDIDATE = "CANDIDATE"
    TRIGGERED = "TRIGGERED"
    CLEARED = "CLEARED"


class CommandPublisher(Protocol):
    def publish_command(self, junction_id: str, action: str) -> bool:
        """Publish {"action": preempt|release}. True if accepted while connected."""
        ...


@dataclass
class PairData:
    state: PairState = PairState.IDLE
    closest_distance: Optional[float] = None
    triggered_at: Optional[float] = None
    matched_arm: Optional[int] = None


def _accuracy_m(loc: LocationUpdate) -> float:
    if loc.accuracy is None:
        return float(DEFAULT_ACCURACY_M)
    return float(loc.accuracy)


def _bearing_ok(loc: LocationUpdate, junc: Junction) -> tuple[bool, Optional[int], float]:
    heading_to_junc = bearing_deg(loc.lat, loc.longitude, junc.latitude, junc.longitude)
    ang = angular_diff_deg(loc.bearing, heading_to_junc)  # type: ignore[arg-type]
    arm = matched_arm_index(loc.bearing, junc.approach_bearings)  # type: ignore[arg-type]
    ok = ang <= BEARING_TOL_DEG and arm is not None
    return ok, arm, ang


class PreemptionEngine:
    def __init__(
        self,
        junctions: list[Junction],
        publisher: CommandPublisher,
        clock: Callable[[], float],
        connected: Callable[[], bool] | None = None,
    ) -> None:
        self.junctions = junctions
        self.publisher = publisher
        self.clock = clock
        self.connected = connected or (lambda: True)
        self._lock = threading.Lock()
        self._pairs: dict[tuple[str, str], PairData] = {}

    def pair(self, ambulance_id: str, junction_id: str) -> PairData:
        return self._pairs.get((ambulance_id, junction_id), PairData())

    def handle_location(self, loc: LocationUpdate) -> None:
        with self._lock:
            for junc in self.junctions:
                self._process(loc, junc)

    def check_timeouts(self) -> None:
        with self._lock:
            now = self.clock()
            for (amb_id, junc_id), pair in list(self._pairs.items()):
                if pair.state != PairState.TRIGGERED or pair.triggered_at is None:
                    continue
                if now - pair.triggered_at >= MAX_HOLD_S:
                    self._try_release(amb_id, junc_id, pair, "timeout")

    def shutdown_releases(self) -> None:
        with self._lock:
            for (amb_id, junc_id), pair in list(self._pairs.items()):
                if pair.state == PairState.TRIGGERED:
                    self._try_release(amb_id, junc_id, pair, "shutdown", force=True)

    def _process(self, loc: LocationUpdate, junc: Junction) -> None:
        key = (loc.ambulance_id, junc.junction_id)
        pair = self._pairs.setdefault(key, PairData())
        dist = haversine_m(loc.lat, loc.longitude, junc.latitude, junc.longitude)
        accuracy = _accuracy_m(loc)
        tag = loc.ambulance_id
        jid = junc.junction_id

        if pair.state == PairState.CLEARED:
            if dist > RADIUS_M:
                pair.state = PairState.IDLE
                pair.closest_distance = None
                pair.triggered_at = None
                pair.matched_arm = None
                print(f"[{tag}] {jid} re-armed to IDLE (beyond {RADIUS_M}m)", flush=True)
            else:
                return

        if loc.bearing is None:
            print(f"[{tag}] {jid} skipped: bearing null", flush=True)
            return

        if pair.state == PairState.TRIGGERED:
            self._maybe_release_triggered(loc, junc, pair, dist, accuracy)
            return

        if dist > RADIUS_M:
            self._drop_candidate(pair, tag, jid, "distance")
            return

        if loc.altitude is not None and (loc.altitude - junc.elevation) > ELEV_MAX_M:
            self._drop_candidate(pair, tag, jid, "elevation")
            return

        if loc.speed < min_speed_ms() and pair.state != PairState.CANDIDATE:
            print(f"[{tag}] {jid} rejected: speed", flush=True)
            return

        ok, arm, _ang = _bearing_ok(loc, junc)
        if not ok:
            self._drop_candidate(pair, tag, jid, "bearing")
            return

        if pair.closest_distance is None or dist < pair.closest_distance:
            pair.closest_distance = dist
        pair.matched_arm = arm

        t_eff = t_eff_seconds()
        if loc.speed <= 0:
            if pair.state == PairState.IDLE:
                pair.state = PairState.CANDIDATE
            print(
                f"[{tag}] dist={dist:.0f}m bearing_ok(arm={arm}) speed=0.0m/s ETA=n/a "
                f"(speed 0, never trigger) T_eff={t_eff:.0f}s",
                flush=True,
            )
            return

        eta = dist / loc.speed
        if eta <= t_eff:
            if self._try_trigger(tag, jid, pair):
                print(
                    f"[{tag}] dist={dist:.0f}m bearing_ok(arm={arm}) speed={loc.speed:.1f}m/s "
                    f"ETA={eta:.0f}s <= T_eff={t_eff:.0f}s -> TRIGGERED",
                    flush=True,
                )
                print(f"[{jid}] Published preempt command for {tag}", flush=True)
            else:
                print(
                    f"[{tag}] dist={dist:.0f}m bearing_ok(arm={arm}) speed={loc.speed:.1f}m/s "
                    f"ETA={eta:.0f}s <= T_eff={t_eff:.0f}s (preempt deferred)",
                    flush=True,
                )
        else:
            pair.state = PairState.CANDIDATE
            print(
                f"[{tag}] dist={dist:.0f}m bearing_ok(arm={arm}) speed={loc.speed:.1f}m/s "
                f"ETA={eta:.0f}s > T_eff={t_eff:.0f}s",
                flush=True,
            )

    def _drop_candidate(self, pair: PairData, tag: str, jid: str, reason: str) -> None:
        if pair.state == PairState.CANDIDATE:
            pair.state = PairState.IDLE
            pair.closest_distance = None
            pair.matched_arm = None
        print(f"[{tag}] {jid} rejected: {reason}", flush=True)

    def _maybe_release_triggered(
        self,
        loc: LocationUpdate,
        junc: Junction,
        pair: PairData,
        dist: float,
        accuracy: float,
    ) -> None:
        closest = pair.closest_distance if pair.closest_distance is not None else dist
        if dist > closest + accuracy:
            self._try_release(loc.ambulance_id, junc.junction_id, pair, "distance increasing")
            return
        ok, _arm, _ang = _bearing_ok(loc, junc)
        if not ok:
            self._try_release(loc.ambulance_id, junc.junction_id, pair, "bearing")
            return
        now = self.clock()
        if pair.triggered_at is not None and now - pair.triggered_at >= MAX_HOLD_S:
            self._try_release(loc.ambulance_id, junc.junction_id, pair, "timeout")
            return
        if dist < closest:
            pair.closest_distance = dist

    def _try_trigger(self, ambulance_id: str, junction_id: str, pair: PairData) -> bool:
        if not self.connected():
            print(f"[{junction_id}] preempt deferred (disconnected) for {ambulance_id}", flush=True)
            return False
        if not self.publisher.publish_command(junction_id, "preempt"):
            print(f"[{junction_id}] preempt publish not accepted for {ambulance_id}", flush=True)
            return False
        pair.state = PairState.TRIGGERED
        pair.triggered_at = self.clock()
        return True

    def _try_release(
        self,
        ambulance_id: str,
        junction_id: str,
        pair: PairData,
        reason: str,
        force: bool = False,
    ) -> None:
        accepted = False
        if self.connected() or force:
            accepted = self.publisher.publish_command(junction_id, "release")
        if not accepted and not force:
            print(f"[{junction_id}] release deferred ({reason}) for {ambulance_id}", flush=True)
            return
        pair.state = PairState.CLEARED
        pair.triggered_at = None
        print(f"[{ambulance_id}] {junction_id} -> CLEARED ({reason})", flush=True)
        print(f"[{junction_id}] Published release command", flush=True)
