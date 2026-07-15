"""
Tests for Week 6: Release-17 GNSS-assisted pre-compensation.

Physics tests use fixed, hand-checkable inputs. The pass tests run the
real geometry pipeline against the verified sample TLE from earlier
weeks.
"""

from skyfield.api import EarthSatellite, load

from aiprecomp.nr_tolerances import (
    cyclic_prefix_us,
    freq_error_tolerance_hz,
    NTN_UE_FREQ_ERROR_PPM,
)
from aiprecomp.pass_geometry import compute_pass
from aiprecomp.ue_precomp import simulate_precompensation
from aiprecomp.analysis import analyse
from aiprecomp.timing_doppler import SPEED_OF_LIGHT_M_S
from tests.sample_tle import SAMPLE_NAME, SAMPLE_LINE1, SAMPLE_LINE2

CARRIER = 2.0e9
STEP = 0.05
LAT, LON, ELEV = 57.1497, -2.0943, 65


def _pass():
    ts = load.timescale()
    sat = EarthSatellite(SAMPLE_LINE1, SAMPLE_LINE2, SAMPLE_NAME, ts)
    return compute_pass(
        SAMPLE_LINE1, SAMPLE_LINE2, SAMPLE_NAME, LAT, LON, ELEV,
        min_elevation_deg=5.0, search_hours=24.0,
        step_seconds=STEP, start_time=sat.epoch,
    )


def test_freq_tolerance_is_200hz_at_s_band():
    # 0.1 ppm of 2 GHz = 200 Hz
    assert abs(freq_error_tolerance_hz(2.0e9) - 200.0) < 1e-6
    assert NTN_UE_FREQ_ERROR_PPM == 0.1


def test_cyclic_prefix_halves_as_scs_doubles():
    assert abs(cyclic_prefix_us(15) - 2 * cyclic_prefix_us(30)) < 0.02
    assert abs(cyclic_prefix_us(30) - 2 * cyclic_prefix_us(60)) < 0.02


def test_fresh_precompensation_leaves_no_residual():
    # With perfect knowledge and zero staleness the correction is exact.
    samples = _pass()
    res = simulate_precompensation(samples, CARRIER, STEP, staleness_seconds=0.0)
    assert max(abs(r.residual_ta_us) for r in res) < 1e-9
    assert max(abs(r.residual_doppler_hz) for r in res) < 1e-9


def test_residual_grows_with_staleness():
    samples = _pass()
    small = simulate_precompensation(samples, CARRIER, STEP, staleness_seconds=0.1)
    large = simulate_precompensation(samples, CARRIER, STEP, staleness_seconds=1.0)
    assert max(abs(r.residual_ta_us) for r in large) > \
        max(abs(r.residual_ta_us) for r in small)


def test_stale_correction_breaks_cyclic_prefix():
    # The core finding: a correction one second old is already useless.
    samples = _pass()
    res = simulate_precompensation(samples, CARRIER, STEP, staleness_seconds=1.0)
    assert max(abs(r.residual_ta_us) for r in res) > cyclic_prefix_us(15)


def test_gnss_error_is_negligible_compared_to_staleness():
    # A realistic 10 m GNSS error costs far less timing budget than
    # one second of staleness. This is a real finding, locked in.
    samples = _pass()
    gnss = simulate_precompensation(
        samples, CARRIER, STEP, staleness_seconds=0.0, gnss_error_m=10.0
    )
    stale = simulate_precompensation(
        samples, CARRIER, STEP, staleness_seconds=1.0, gnss_error_m=0.0
    )
    gnss_worst = max(abs(r.residual_ta_us) for r in gnss)
    stale_worst = max(abs(r.residual_ta_us) for r in stale)
    assert gnss_worst < cyclic_prefix_us(15)   # 10 m GNSS error stays in budget
    assert stale_worst > 10 * gnss_worst       # staleness dominates by 10x+


def test_simulation_agrees_with_closed_form_refresh_limit():
    # Two independent methods must agree: the swept simulation and the
    # analytic max_refresh = CP * c / (2 * max_range_rate).
    samples = _pass()
    f = analyse(
        samples, CARRIER, STEP, scs_khz=15,
        staleness_grid=[0.05, 0.1, 0.2, 0.3, 0.35, 0.4, 0.5, 1.0, 2.0],
    )
    assert f.max_refresh_ta_s is not None
    # simulated limit sits just below the analytic one, within one grid step
    assert f.max_refresh_ta_s <= f.analytic_max_refresh_ta_s
    assert f.analytic_max_refresh_ta_s - f.max_refresh_ta_s < 0.1


def test_timing_is_the_binding_constraint():
    # Timing breaks before frequency does - the week's headline finding.
    samples = _pass()
    f = analyse(
        samples, CARRIER, STEP, scs_khz=15,
        staleness_grid=[0.05, 0.1, 0.2, 0.3, 0.35, 0.4, 0.5, 1.0, 1.25, 1.5, 2.0],
    )
    assert f.binding_constraint == "timing"
    assert f.max_refresh_ta_s < f.max_refresh_doppler_s
