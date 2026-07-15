"""
Turn the pre-compensation simulation into the two findings that matter.

FINDING 1 - does pre-compensation work at all?
Compare the raw impairment (what the link faces with no correction)
against the residual left after Release-17 pre-compensation. With fresh
corrections this is a reduction of several orders of magnitude, which is
the whole reason the scheme exists.

FINDING 2 - how often must the correction be refreshed?
Pre-compensation is only as good as it is fresh. Sweep the staleness of
the applied correction and find the largest refresh interval that still
keeps the residual inside the 3GPP tolerances. This turns "you must
update it often" into an actual number, and reveals which of timing or
frequency is the binding constraint.

There is also a closed-form cross-check. Residual timing error grows at
2 * range_rate / c per second of staleness, so the timing-limited
refresh interval is approximately:

    max_refresh = CP * c / (2 * max_range_rate)

The simulation and this formula should agree - if they don't, something
is wrong.
"""

from dataclasses import dataclass

from aiprecomp.timing_doppler import (
    required_timing_advance_us,
    doppler_shift_hz,
    SPEED_OF_LIGHT_M_S,
)
from aiprecomp.ue_precomp import simulate_precompensation
from aiprecomp.nr_tolerances import cyclic_prefix_us, freq_error_tolerance_hz


@dataclass
class StalenessPoint:
    staleness_s: float
    max_residual_ta_us: float
    max_residual_doppler_hz: float
    pct_ta_within_cp: float
    pct_doppler_within_tolerance: float


@dataclass
class PrecompFindings:
    carrier_freq_hz: float
    scs_khz: int
    cp_us: float
    freq_tolerance_hz: float

    # Finding 1: raw impairment vs residual after fresh pre-compensation
    max_uncompensated_ta_us: float
    max_uncompensated_doppler_hz: float
    max_residual_ta_us_fresh: float
    max_residual_doppler_hz_fresh: float

    # Finding 2: refresh requirement
    sweep: list
    max_refresh_ta_s: float | None
    max_refresh_doppler_s: float | None
    analytic_max_refresh_ta_s: float
    binding_constraint: str


def analyse(
    samples: list,
    carrier_freq_hz: float,
    step_seconds: float,
    scs_khz: int = 15,
    staleness_grid: list | None = None,
    gnss_error_m: float = 0.0,
) -> PrecompFindings:
    """Run both findings over a real pass."""
    cp = cyclic_prefix_us(scs_khz)
    ftol = freq_error_tolerance_hz(carrier_freq_hz)

    # --- Finding 1 ---
    uncomp_ta = [required_timing_advance_us(s.slant_range_km) for s in samples]
    uncomp_dopp = [doppler_shift_hz(s.range_rate_m_s, carrier_freq_hz) for s in samples]

    fresh = simulate_precompensation(
        samples, carrier_freq_hz, step_seconds,
        staleness_seconds=0.0, gnss_error_m=gnss_error_m,
    )
    max_res_ta_fresh = max(abs(r.residual_ta_us) for r in fresh)
    max_res_dopp_fresh = max(abs(r.residual_doppler_hz) for r in fresh)

    # --- Finding 2 ---
    if staleness_grid is None:
        staleness_grid = [
            round(step_seconds * k, 4)
            for k in range(1, int(round(5.0 / step_seconds)) + 1)
        ]

    sweep = []
    for stale in staleness_grid:
        res = simulate_precompensation(
            samples, carrier_freq_hz, step_seconds,
            staleness_seconds=stale, gnss_error_m=gnss_error_m,
        )
        if not res:
            continue
        sweep.append(
            StalenessPoint(
                staleness_s=stale,
                max_residual_ta_us=max(abs(r.residual_ta_us) for r in res),
                max_residual_doppler_hz=max(abs(r.residual_doppler_hz) for r in res),
                pct_ta_within_cp=sum(
                    1 for r in res if abs(r.residual_ta_us) <= cp
                ) / len(res) * 100.0,
                pct_doppler_within_tolerance=sum(
                    1 for r in res if abs(r.residual_doppler_hz) <= ftol
                ) / len(res) * 100.0,
            )
        )

    # Largest staleness where the WHOLE pass still fits inside the tolerance
    ta_ok = [p.staleness_s for p in sweep if p.max_residual_ta_us <= cp]
    dopp_ok = [p.staleness_s for p in sweep if p.max_residual_doppler_hz <= ftol]
    max_refresh_ta = max(ta_ok) if ta_ok else None
    max_refresh_dopp = max(dopp_ok) if dopp_ok else None

    # Closed-form cross-check for the timing limit
    max_range_rate = max(abs(s.range_rate_m_s) for s in samples)
    ta_growth_us_per_s = 2.0 * max_range_rate / SPEED_OF_LIGHT_M_S * 1e6
    analytic = cp / ta_growth_us_per_s if ta_growth_us_per_s > 0 else float("inf")

    if max_refresh_ta is None or max_refresh_dopp is None:
        binding = "timing" if max_refresh_dopp else "frequency"
    else:
        binding = "timing" if max_refresh_ta <= max_refresh_dopp else "frequency"

    return PrecompFindings(
        carrier_freq_hz=carrier_freq_hz,
        scs_khz=scs_khz,
        cp_us=cp,
        freq_tolerance_hz=ftol,
        max_uncompensated_ta_us=max(uncomp_ta),
        max_uncompensated_doppler_hz=max(abs(d) for d in uncomp_dopp),
        max_residual_ta_us_fresh=max_res_ta_fresh,
        max_residual_doppler_hz_fresh=max_res_dopp_fresh,
        sweep=sweep,
        max_refresh_ta_s=max_refresh_ta,
        max_refresh_doppler_s=max_refresh_dopp,
        analytic_max_refresh_ta_s=analytic,
        binding_constraint=binding,
    )


def summarise(f: PrecompFindings) -> str:
    lines = [
        f"Carrier: {f.carrier_freq_hz/1e9:.2f} GHz | SCS {f.scs_khz} kHz",
        f"Tolerances: cyclic prefix {f.cp_us} us | residual frequency "
        f"+/-{f.freq_tolerance_hz:.0f} Hz (0.1 ppm, TS 38.101-5)",
        "",
        "FINDING 1 - does pre-compensation work?",
        f"  Uncompensated timing advance:  {f.max_uncompensated_ta_us:,.0f} us",
        f"  Residual after fresh pre-comp: {f.max_residual_ta_us_fresh:.4f} us",
        f"  Uncompensated Doppler:         {f.max_uncompensated_doppler_hz:,.0f} Hz",
        f"  Residual after fresh pre-comp: {f.max_residual_doppler_hz_fresh:.4f} Hz",
        "",
        "FINDING 2 - how fresh must the correction be?",
    ]
    if f.max_refresh_ta_s is not None:
        lines.append(
            f"  Timing:    refresh at least every {f.max_refresh_ta_s*1000:.0f} ms "
            f"to keep the whole pass inside the cyclic prefix"
        )
    else:
        lines.append("  Timing:    no tested refresh interval kept the pass within CP")
    if f.max_refresh_doppler_s is not None:
        lines.append(
            f"  Frequency: refresh at least every {f.max_refresh_doppler_s*1000:.0f} ms "
            f"to stay inside 0.1 ppm"
        )
    else:
        lines.append("  Frequency: no tested refresh interval stayed within 0.1 ppm")

    lines += [
        f"  Binding constraint: {f.binding_constraint.upper()}",
        f"  Closed-form check (timing): {f.analytic_max_refresh_ta_s*1000:.0f} ms "
        f"= CP * c / (2 * max range rate)",
    ]
    return "\n".join(lines)
