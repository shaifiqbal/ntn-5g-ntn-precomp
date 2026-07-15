"""
The 3GPP tolerances that pre-compensation has to land inside.

The whole point of Release-17 NTN pre-compensation is not to make the
timing advance and Doppler small - they are what they are, set by
physics. The point is to make what is LEFT OVER after correction
("residual impairment") small enough that the satellite link looks like
an ordinary terrestrial NR link to the rest of the stack.

So this module holds the two published limits the residuals are judged
against.

--- Residual frequency error ---
TS 38.101-5 is the RF specification for NTN satellite UEs. It requires
the NTN UE's modulated carrier frequency to be accurate to within
+/- 0.1 ppm compared to the "ideally pre-compensated reference uplink
carrier frequency". That phrasing matters: the requirement is defined
AGAINST ideal pre-compensation, so it is exactly a limit on residual
Doppler error after the UE has done its correction.

At S-band (2 GHz) that is a budget of only +/- 200 Hz.

--- Residual timing error ---
There is no single "residual TA" number to quote, so we use the
physical one that matters: the cyclic prefix. Uplink symbols from
different UEs must arrive inside the CP window or they smear into the
next symbol (inter-symbol interference). At 15 kHz subcarrier spacing
with normal CP the CP is about 4.69 microseconds (the first symbol of
each half-subframe is longer, about 5.21 us). We use the 4.69 us
figure as the strict case.

Note this is a physical-plausibility yardstick chosen for illustration,
not a formally specified "maximum residual TA" from the standard - see
the README. It is the right order of magnitude and the right physical
constraint.
"""

# --- Residual frequency error (TS 38.101-5, NTN UE) ---
NTN_UE_FREQ_ERROR_PPM = 0.1


def freq_error_tolerance_hz(carrier_freq_hz: float) -> float:
    """
    The +/- residual frequency budget in Hz for a given carrier, from the
    0.1 ppm NTN UE requirement. At 2 GHz this is 200 Hz.
    """
    return NTN_UE_FREQ_ERROR_PPM * 1e-6 * carrier_freq_hz


# --- Cyclic prefix, normal CP, by subcarrier spacing ---
# CP scales as 1/SCS: 4.69 us at 15 kHz, halving each time SCS doubles.
CP_NORMAL_US_BY_SCS_KHZ = {
    15: 4.69,
    30: 2.34,
    60: 1.17,
    120: 0.59,
}

# The first symbol of each 0.5 ms half-subframe has a longer CP.
CP_LONG_FIRST_SYMBOL_15KHZ_US = 5.21


def cyclic_prefix_us(scs_khz: int = 15) -> float:
    """Normal cyclic prefix duration for a given subcarrier spacing."""
    if scs_khz not in CP_NORMAL_US_BY_SCS_KHZ:
        raise ValueError(
            f"Unsupported subcarrier spacing {scs_khz} kHz. "
            f"Supported: {sorted(CP_NORMAL_US_BY_SCS_KHZ)}"
        )
    return CP_NORMAL_US_BY_SCS_KHZ[scs_khz]
