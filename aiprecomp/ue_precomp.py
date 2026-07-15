"""
The Release-17 GNSS-assisted UE pre-compensation, implemented.

WHAT 3GPP ACTUALLY SPECIFIES
----------------------------
In Release-17 NTN, the network does not correct each user's delay and
Doppler individually - that would not scale. Instead the work is pushed
to the handset:

  1. The satellite broadcasts its own ephemeris (position and velocity)
     in a System Information Block.
  2. The UE is required to have GNSS, so it knows its own position.
  3. From those two, the UE computes the distance and the relative
     radial velocity to the satellite itself.
  4. It pre-computes the timing advance and the Doppler shift, and
     applies them to its uplink BEFORE transmitting.

The result is that the signal arrives at the satellite already
corrected, and the base station can operate as though it were serving
an ordinary terrestrial cell.

WHY THIS ISN'T THE END OF THE STORY
-----------------------------------
With perfect knowledge and zero delay, pre-compensation is exact and
the residual error is zero. That is trivially true and not interesting.
Real handsets have two imperfections that this module models:

  * STALENESS. The correction is computed at one instant and applied a
    moment later. A LEO satellite covers several kilometres per second,
    so a correction that was perfect when calculated is already wrong
    when it is used. This is modelled by `staleness_seconds`.

  * GNSS POSITION ERROR. The UE's own position is known to a few
    metres, not exactly. Modelled by `gnss_error_m`.

What is left over after correction is the RESIDUAL, and the residual is
what must fit inside the 3GPP tolerances in nr_tolerances.py.
"""

import random
from dataclasses import dataclass

from aiprecomp.timing_doppler import (
    required_timing_advance_us,
    doppler_shift_hz,
    SPEED_OF_LIGHT_M_S,
)


@dataclass
class PrecompSample:
    """One moment: what was truly needed, what the UE applied, what's left."""

    time_utc: str
    elevation_deg: float
    slant_range_km: float

    true_ta_us: float
    applied_ta_us: float
    residual_ta_us: float

    true_doppler_hz: float
    applied_doppler_hz: float
    residual_doppler_hz: float


def simulate_precompensation(
    samples: list,
    carrier_freq_hz: float,
    step_seconds: float,
    staleness_seconds: float = 0.0,
    gnss_error_m: float = 0.0,
    random_seed: int = 42,
) -> list[PrecompSample]:
    """
    Run the Release-17 pre-compensation over a real pass.

    samples: ordered PassSample list for one pass (from pass_geometry).
    staleness_seconds: how old the applied correction is when it lands.
    gnss_error_m: 1-sigma error in the UE's knowledge of its own position,
        which shows up as an error in the believed range to the satellite.

    Returns one PrecompSample per moment where a correction of the
    requested staleness is available.
    """
    if step_seconds <= 0:
        raise ValueError("step_seconds must be positive")
    if staleness_seconds < 0:
        raise ValueError("staleness_seconds cannot be negative")

    stale_steps = int(round(staleness_seconds / step_seconds))

    rng = random.Random(random_seed)

    # Truth at every sample
    true_ta = [required_timing_advance_us(s.slant_range_km) for s in samples]
    true_dopp = [doppler_shift_hz(s.range_rate_m_s, carrier_freq_hz) for s in samples]

    # What the UE BELIEVES at every sample: truth plus its GNSS range error.
    # A position error of e metres shows up as up to e metres of range error,
    # which is a round-trip timing error of 2e/c.
    believed_ta = []
    for i, s in enumerate(samples):
        range_err_m = rng.gauss(0.0, gnss_error_m) if gnss_error_m > 0 else 0.0
        ta_err_us = (2.0 * range_err_m / SPEED_OF_LIGHT_M_S) * 1e6
        believed_ta.append(true_ta[i] + ta_err_us)

    # GNSS position error barely perturbs the radial VELOCITY estimate, so
    # believed Doppler tracks truth closely; staleness dominates there.
    believed_dopp = list(true_dopp)

    out = []
    for i in range(stale_steps, len(samples)):
        src = i - stale_steps  # the moment the correction was computed

        applied_ta = believed_ta[src]
        applied_dopp = believed_dopp[src]

        out.append(
            PrecompSample(
                time_utc=samples[i].time_utc,
                elevation_deg=samples[i].elevation_deg,
                slant_range_km=samples[i].slant_range_km,
                true_ta_us=true_ta[i],
                applied_ta_us=applied_ta,
                residual_ta_us=true_ta[i] - applied_ta,
                true_doppler_hz=true_dopp[i],
                applied_doppler_hz=applied_dopp,
                residual_doppler_hz=true_dopp[i] - applied_dopp,
            )
        )

    return out
