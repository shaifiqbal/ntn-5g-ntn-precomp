"""
Fetch live satellite orbital data (TLEs) from Celestrak.

A TLE (Two-Line Element set) is a short text record describing a
satellite's orbit at a particular moment (the "epoch"). It does NOT
contain any information about the satellite's radio transmitter -
only its position and motion in space.
"""

import requests

CELESTRAK_URL = "https://celestrak.org/NORAD/elements/gp.php"


def fetch_tle_group(group: str = "starlink") -> list[tuple[str, str, str]]:
    """
    Download all TLEs for a satellite group from Celestrak.

    Parameters
    ----------
    group : name of the Celestrak group, e.g. "starlink", "noaa", "weather"

    Returns
    -------
    A list of (name, line1, line2) tuples, one per satellite.
    """
    params = {"GROUP": group, "FORMAT": "tle"}
    response = requests.get(CELESTRAK_URL, params=params, timeout=15)
    response.raise_for_status()

    lines = [line.strip() for line in response.text.splitlines() if line.strip()]

    satellites = []
    for i in range(0, len(lines) - 2, 3):
        name, line1, line2 = lines[i], lines[i + 1], lines[i + 2]
        satellites.append((name, line1, line2))

    if not satellites:
        raise ValueError(f"No TLEs returned for group '{group}' - check the group name")

    return satellites


def fetch_single_satellite(name_query: str, group: str = "starlink") -> tuple[str, str, str]:
    """
    Fetch one specific satellite's TLE by matching part of its name.

    Example: fetch_single_satellite("STARLINK-1007")
    """
    satellites = fetch_tle_group(group)
    for name, line1, line2 in satellites:
        if name_query.upper() in name.upper():
            return name, line1, line2

    raise ValueError(f"No satellite matching '{name_query}' found in group '{group}'")
