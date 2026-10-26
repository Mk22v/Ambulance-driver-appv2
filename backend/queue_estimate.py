"""Queue delay estimate used in T_eff.

The prototype uses a fixed Q_EST. Replace the body of queue_estimate_seconds
with a time-of-day lookup later; callers should keep using these functions.
"""

from __future__ import annotations

from datetime import datetime, timezone

from config import MARGIN, Q_EST, T_SWITCH


def queue_estimate_seconds(now: datetime | None = None) -> float:
    """Seconds of estimated queue delay at `now`.

    Prototype: always Q_EST. Later, branch on local time-of-day here only.
    """
    _ = now or datetime.now(timezone.utc)
    return float(Q_EST)


def t_eff_seconds(now: datetime | None = None) -> float:
    return float(T_SWITCH) + queue_estimate_seconds(now) + float(MARGIN)
