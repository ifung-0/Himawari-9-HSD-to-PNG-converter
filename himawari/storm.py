"""Typhoon auto-crop & storm-following timelapse trajectory helpers.

Connects the typhoon track data (ATCF / IBTrACS / local JSON) with flat-map
region selection so users can:
  * Auto-center flat-map bounds on an active tropical cyclone with one click.
  * Pan the crop window frame-by-frame during a timelapse to keep a moving
    typhoon eye centered across the entire animation.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

WEB_MERCATOR_SAFE_LAT = 80.0


def _as_utc(value: datetime) -> datetime:
    return value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)


def normalize_himawari_lon(lon: float) -> float:
    """Normalize longitude into Himawari's 0..360 E convention when crossing 180."""
    val = float(lon)
    if val < 0.0:
        val += 360.0
    return val


def compute_storm_crop_bounds(
    lat: float,
    lon: float,
    half_span_deg: float = 14.0,
) -> tuple[float, float, float, float]:
    """Return ``(min_lat, max_lat, min_lon, max_lon)`` centered on ``(lat, lon)``."""
    span = max(2.0, min(55.0, float(half_span_deg)))
    center_lat = max(-WEB_MERCATOR_SAFE_LAT + 2.0, min(WEB_MERCATOR_SAFE_LAT - 2.0, float(lat)))
    center_lon = normalize_himawari_lon(lon)

    min_lat = max(-WEB_MERCATOR_SAFE_LAT, round(center_lat - span, 3))
    max_lat = min(WEB_MERCATOR_SAFE_LAT, round(center_lat + span, 3))
    # Keep flat longitude slightly wider than latitude for comfortable 4:3 framing.
    lon_span = round(span * 1.15, 3)
    min_lon = max(-360.0, round(center_lon - lon_span, 3))
    max_lon = min(360.0, round(center_lon + lon_span, 3))
    if min_lat >= max_lat:
        min_lat, max_lat = center_lat - 2.0, center_lat + 2.0
    if min_lon >= max_lon:
        min_lon, max_lon = center_lon - 2.0, center_lon + 2.0
    return min_lat, max_lat, min_lon, max_lon


def _storm_intensity_score(track: Any, idx: int) -> tuple[float, float]:
    pts = getattr(track, "points", ())
    if not pts or idx < 0 or idx >= len(pts):
        return (0.0, 0.0)
    pt = pts[idx]
    wind = float(getattr(pt, "wind_kt", None) or getattr(pt, "max_wind_kt", 0.0) or 0.0)
    pressure = getattr(pt, "pressure_hpa", None)
    inv_pressure = 1100.0 - float(pressure) if pressure else 0.0
    return (wind, inv_pressure)


def find_storm_for_center(
    active_tracks: list[tuple[Any, int]],
    storm_query: str = "",
) -> tuple[Any, int] | None:
    """Pick the matching storm by name/id, or the strongest active storm."""
    if not active_tracks:
        return None
    query = str(storm_query or "").strip().lower()
    if query:
        for track, idx in active_tracks:
            name = str(getattr(track, "name", "")).lower()
            sid = str(getattr(track, "identifier", "") or getattr(track, "storm_id", "")).lower()
            if query in name or query in sid:
                return track, idx
    return max(active_tracks, key=lambda pair: _storm_intensity_score(pair[0], pair[1]))


def interpolated_storm_position(track: Any, target_time: datetime) -> tuple[float, float] | None:
    """Linearly interpolate ``(lat, lon)`` along ``track.points`` at ``target_time``."""
    raw_points = list(getattr(track, "points", ()))
    if not raw_points:
        return None
    timed_points = [p for p in raw_points if getattr(p, "time", None) is not None]
    if not timed_points:
        pt = raw_points[0]
        return float(pt.lat), normalize_himawari_lon(pt.lon)
    target_utc = _as_utc(target_time)
    timed_points.sort(key=lambda p: _as_utc(p.time))
    if target_utc <= _as_utc(timed_points[0].time):
        return float(timed_points[0].lat), normalize_himawari_lon(timed_points[0].lon)
    if target_utc >= _as_utc(timed_points[-1].time):
        return float(timed_points[-1].lat), normalize_himawari_lon(timed_points[-1].lon)

    for prev_pt, next_pt in zip(timed_points, timed_points[1:]):
        t0 = _as_utc(prev_pt.time)
        t1 = _as_utc(next_pt.time)
        if t0 <= target_utc <= t1:
            total_s = (t1 - t0).total_seconds()
            if total_s <= 0:
                return float(prev_pt.lat), normalize_himawari_lon(prev_pt.lon)
            frac = (target_utc - t0).total_seconds() / total_s
            lat = float(prev_pt.lat) + (float(next_pt.lat) - float(prev_pt.lat)) * frac
            lon1 = normalize_himawari_lon(prev_pt.lon)
            lon2 = normalize_himawari_lon(next_pt.lon)
            # Shortest angular path across 0/360
            delta = ((lon2 - lon1 + 180.0) % 360.0) - 180.0
            lon = lon1 + delta * frac
            return lat, lon
    return float(timed_points[-1].lat), normalize_himawari_lon(timed_points[-1].lon)
