"""
Compute a single real satellite's pass geometry over a ground station,
sampled over time, including the range rate needed for Doppler.

This is the Week 2 pass-geometry idea, focused on what the 5G timing and
Doppler analysis needs: for each moment of a real pass, the elevation,
the slant range (for timing advance), and the range rate (for Doppler).
"""

from dataclasses import dataclass
from datetime import timedelta

from skyfield.api import EarthSatellite, Topos, load


@dataclass
class PassSample:
    time_utc: str
    elevation_deg: float
    slant_range_km: float
    range_rate_m_s: float  # negative = approaching


def compute_pass(
    line1: str,
    line2: str,
    sat_name: str,
    latitude_deg: float,
    longitude_deg: float,
    elevation_m: float = 0.0,
    min_elevation_deg: float = 10.0,
    search_hours: float = 12.0,
    step_seconds: int = 10,
    start_time=None,
) -> list[PassSample]:
    """
    Find the next pass above min_elevation_deg and return time-sampled
    geometry across it. Returns [] if no pass is found in the window.
    """
    ts = load.timescale()
    satellite = EarthSatellite(line1, line2, sat_name, ts)
    ground = Topos(
        latitude_degrees=latitude_deg,
        longitude_degrees=longitude_deg,
        elevation_m=elevation_m,
    )

    t0 = start_time if start_time is not None else ts.now()
    t1 = ts.from_datetime(t0.utc_datetime() + timedelta(hours=search_hours))

    times, events = satellite.find_events(
        ground, t0, t1, altitude_degrees=min_elevation_deg
    )
    if len(times) < 2:
        return []

    rise_time = set_time = None
    for t, event in zip(times, events):
        if event == 0 and rise_time is None:
            rise_time = t
        elif event == 2 and rise_time is not None:
            set_time = t
            break
    if rise_time is None or set_time is None:
        return []

    duration_s = (set_time.utc_datetime() - rise_time.utc_datetime()).total_seconds()
    n_steps = max(int(duration_s / step_seconds), 1)

    samples = []
    for i in range(n_steps + 1):
        t = ts.from_datetime(rise_time.utc_datetime() + timedelta(seconds=i * step_seconds))
        alt, az, dist = (satellite - ground).at(t).altaz()

        t_next = ts.from_datetime(
            rise_time.utc_datetime() + timedelta(seconds=i * step_seconds + 1)
        )
        dist_next = (satellite - ground).at(t_next).altaz()[2]
        range_rate_m_s = (dist_next.km - dist.km) * 1000.0  # metres per second

        samples.append(
            PassSample(
                time_utc=t.utc_iso(),
                elevation_deg=round(alt.degrees, 3),
                slant_range_km=round(dist.km, 3),
                range_rate_m_s=round(range_rate_m_s, 2),
            )
        )

    return samples
