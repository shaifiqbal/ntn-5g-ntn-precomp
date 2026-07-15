"""
5G NR timing advance and Doppler pre-compensation for a satellite link.

Terrestrial 5G NR is built on two assumptions that quietly break the
moment the "cell tower" is a satellite:

  1. The tower is close (<= ~100 km) and the signal round-trip is short.
  2. The tower is essentially stationary, so the carrier frequency the
     handset sees is the frequency the tower sent.

A LEO satellite is 500-2000 km away and moving at ~7.5 km/s. This module
computes the two corrections 5G has to apply to cope, and compares them
against the real limits built into the 5G NR standard.

--- Timing advance (TA) ---
The handset must transmit EARLY so its signal arrives at the receiver
aligned with everyone else's. The required advance is the round-trip
propagation time. 5G NR's largest standard timing-advance command
(15 kHz subcarrier spacing, 11-bit TA) tops out at 667 microseconds,
which corresponds to about 100 km one-way distance. Beyond that, the
standard terrestrial TA command simply cannot express the delay.

--- Doppler shift ---
The satellite's motion shifts the carrier frequency. The handset (or
network) must pre-compensate, or the signal lands at the wrong
frequency and the receiver can't lock onto it. Doppler scales with
carrier frequency and with the rate the distance is changing.

All figures about the 5G NR standard here are published 3GPP values;
the satellite geometry is real (from a live TLE). See the README for
sources.
"""

from dataclasses import dataclass

SPEED_OF_LIGHT_M_S = 299_792_458.0

# --- Published 5G NR standard reference values (3GPP) ---
# Largest standard timing-advance command, 15 kHz subcarrier spacing,
# 11-bit TA: ~667 microseconds one-way-equivalent ~100 km.
NR_MAX_TA_MICROSECONDS = 667.0
NR_MAX_TA_RANGE_KM = 100.0

# Longest PRACH cyclic prefix (~1.37 ms) supports initial access out to
# ~200 km - the absolute terrestrial ceiling before NTN-specific
# preamble formats are needed.
NR_MAX_PRACH_RANGE_KM = 200.0


@dataclass
class TimingDopplerPoint:
    elevation_deg: float
    slant_range_km: float
    # Timing advance
    one_way_delay_us: float
    round_trip_delay_us: float
    ta_within_standard_nr: bool
    # Doppler
    doppler_shift_khz: float
    doppler_rate_khz_s: float


def one_way_delay_us(slant_range_km: float) -> float:
    """Propagation delay one-way, in microseconds, for a given distance."""
    range_m = slant_range_km * 1000.0
    return (range_m / SPEED_OF_LIGHT_M_S) * 1e6


def required_timing_advance_us(slant_range_km: float) -> float:
    """
    The timing advance a handset must apply = round-trip propagation
    time = 2x one-way delay, in microseconds.
    """
    return 2.0 * one_way_delay_us(slant_range_km)


def ta_within_standard_nr(slant_range_km: float) -> bool:
    """
    True if the round-trip delay fits inside 5G NR's largest standard
    timing-advance command (~667 us). Beyond this, standard terrestrial
    TA cannot express the delay and NTN-specific handling is required.
    """
    return required_timing_advance_us(slant_range_km) <= NR_MAX_TA_MICROSECONDS


def doppler_shift_hz(range_rate_m_s: float, carrier_freq_hz: float) -> float:
    """
    Doppler shift in Hz. range_rate_m_s is how fast the distance to the
    satellite is changing (negative = approaching). Approaching gives a
    positive frequency shift, so we negate the range rate.
    """
    return -(range_rate_m_s / SPEED_OF_LIGHT_M_S) * carrier_freq_hz
