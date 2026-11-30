"""Lagna sensitivity check (DESIGN.md 9.11 #2).

If the Lagna sign changes within +/-15 minutes of the given time, the app warns the user to
double-check the birth time. We scan the window minute by minute and locate each sign change
to the second by bisection; the candidates list every sign reached, in time order.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo

from chart_engine.ephemeris import sidereal_ascendant
from chart_engine.houses import sign_index

WINDOW_MINUTES = 15
_STEP = timedelta(minutes=1)
_RESOLUTION = timedelta(seconds=1)


@dataclass(frozen=True)
class LagnaSegment:
    sign_index: int
    start_utc: datetime  # inclusive
    end_utc: datetime  # exclusive, except for the last segment (window end, inclusive)


@dataclass(frozen=True)
class LagnaSensitivity:
    window_minutes: int
    lagna_changes_within_window: bool
    segments: tuple[LagnaSegment, ...]

    def candidates(self, zone: tzinfo) -> list[dict]:
        """Candidates in the DESIGN.md 4 ``candidate`` shape (local HH:MM:SS)."""
        total = (self.segments[-1].end_utc - self.segments[0].start_utc).total_seconds()
        out = []
        for seg in self.segments:
            out.append(
                {
                    "sign_index": seg.sign_index,
                    "from_local": seg.start_utc.astimezone(zone).strftime("%H:%M:%S"),
                    "to_local": seg.end_utc.astimezone(zone).strftime("%H:%M:%S"),
                    "share_of_window": (seg.end_utc - seg.start_utc).total_seconds() / total,
                }
            )
        return out


def lagna_sensitivity(
    utc: datetime, latitude: float, longitude: float, window_minutes: int = WINDOW_MINUTES
) -> LagnaSensitivity:
    start = utc - timedelta(minutes=window_minutes)
    end = utc + timedelta(minutes=window_minutes)

    def sign_at(t: datetime) -> int:
        return sign_index(sidereal_ascendant(t, latitude, longitude))

    samples: list[tuple[datetime, int]] = []
    t = start
    while t < end:
        samples.append((t, sign_at(t)))
        t += _STEP
    samples.append((end, sign_at(end)))

    segments: list[LagnaSegment] = []
    seg_start, seg_sign = samples[0]
    for (t0, s0), (t1, s1) in zip(samples, samples[1:]):
        if s1 == s0:
            continue
        lo, hi = t0, t1  # sign(lo) == s0, sign(hi) != s0
        while hi - lo > _RESOLUTION:
            mid = lo + (hi - lo) / 2
            mid = mid.replace(microsecond=0) if mid.microsecond else mid
            if mid <= lo:
                break
            if sign_at(mid) == s0:
                lo = mid
            else:
                hi = mid
        segments.append(LagnaSegment(seg_sign, seg_start, hi))
        seg_start, seg_sign = hi, sign_at(hi)
    segments.append(LagnaSegment(seg_sign, seg_start, end))
    return LagnaSensitivity(
        window_minutes=window_minutes,
        lagna_changes_within_window=len(segments) > 1,
        segments=tuple(segments),
    )
