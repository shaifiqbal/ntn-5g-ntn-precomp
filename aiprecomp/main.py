"""
Week 6 main script.

Implements 3GPP Release-17 GNSS-assisted pre-compensation over a REAL
Starlink pass over Aberdeen, and answers two questions:

  1. Does pre-compensation actually fix the problem Week 5 exposed?
  2. How often must the correction be refreshed before the residual
     breaks the 3GPP tolerances?

Run with:  python -m aiprecomp.main
"""

import matplotlib.pyplot as plt

from aiprecomp.tle_fetch import fetch_tle_group
from aiprecomp.pass_geometry import compute_pass
from aiprecomp.analysis import analyse, summarise

ABERDEEN_LAT = 57.1497
ABERDEEN_LON = -2.0943
ABERDEEN_ELEV_M = 65

# S-band: the direct-to-handset NTN case (3GPP Rel-17 targets FR1 / sub-6 GHz)
CARRIER_FREQ_HZ = 2.0e9
SCS_KHZ = 15
STEP_SECONDS = 0.05  # 50 ms sampling, fine enough to resolve refresh intervals

STALENESS_GRID = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5,
                  0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 5.0]


def run():
    print("Fetching live Starlink TLEs from Celestrak...")
    satellites = fetch_tle_group("starlink")

    print("Finding a real pass over Aberdeen...")
    samples, chosen = [], None
    for name, l1, l2 in satellites[:40]:
        samples = compute_pass(
            l1, l2, name,
            latitude_deg=ABERDEEN_LAT, longitude_deg=ABERDEEN_LON,
            elevation_m=ABERDEEN_ELEV_M, min_elevation_deg=10.0,
            search_hours=12.0, step_seconds=STEP_SECONDS,
        )
        if samples:
            chosen = name
            break

    if not samples:
        print("No pass found in the search window. Try again shortly.")
        return

    peak = max(s.elevation_deg for s in samples)
    print(f"Analysing {chosen}: {len(samples)} samples, peak elevation {peak:.1f} deg\n")

    findings = analyse(
        samples, CARRIER_FREQ_HZ, STEP_SECONDS,
        scs_khz=SCS_KHZ, staleness_grid=STALENESS_GRID,
    )
    print(summarise(findings))

    # ---- Plot ----
    stale = [p.staleness_s for p in findings.sweep]
    ta_res = [p.max_residual_ta_us for p in findings.sweep]
    dp_res = [p.max_residual_doppler_hz for p in findings.sweep]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))

    ax1.plot(stale, ta_res, marker="o", markersize=4, color="#1f77b4",
             label="Max residual timing error")
    ax1.axhline(findings.cp_us, color="red", linestyle="--",
                label=f"Cyclic prefix limit ({findings.cp_us} us, {SCS_KHZ} kHz SCS)")
    if findings.max_refresh_ta_s:
        ax1.axvline(findings.max_refresh_ta_s, color="green", linestyle=":",
                    label=f"Max refresh {findings.max_refresh_ta_s*1000:.0f} ms")
    ax1.set_xlabel("Age of applied correction (seconds)")
    ax1.set_ylabel("Residual timing error (us)")
    ax1.set_title(f"Residual timing error after Rel-17 pre-compensation\n"
                  f"{chosen} over Aberdeen - uncompensated TA was "
                  f"{findings.max_uncompensated_ta_us:,.0f} us")
    ax1.legend(fontsize=8)
    ax1.grid(True, alpha=0.3)

    ax2.plot(stale, dp_res, marker="o", markersize=4, color="orange",
             label="Max residual frequency error")
    ax2.axhline(findings.freq_tolerance_hz, color="red", linestyle="--",
                label=f"0.1 ppm limit ({findings.freq_tolerance_hz:.0f} Hz, TS 38.101-5)")
    if findings.max_refresh_doppler_s:
        ax2.axvline(findings.max_refresh_doppler_s, color="green", linestyle=":",
                    label=f"Max refresh {findings.max_refresh_doppler_s*1000:.0f} ms")
    ax2.set_xlabel("Age of applied correction (seconds)")
    ax2.set_ylabel("Residual frequency error (Hz)")
    ax2.set_title(f"Residual frequency error at {CARRIER_FREQ_HZ/1e9:.1f} GHz - "
                  f"uncompensated Doppler was {findings.max_uncompensated_doppler_hz:,.0f} Hz")
    ax2.legend(fontsize=8)
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig("ntn_precomp_residuals.png", dpi=150)
    print("\nSaved plot to ntn_precomp_residuals.png")


if __name__ == "__main__":
    run()
