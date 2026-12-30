"""Every number of the driver board, and where it comes from.

Requirements are read from the vendored design basis (``hwcheck.spec``) or
from ``_pending_basis.yaml``. The part values below are design decisions of
this package; what follows from them (range, resolution, thresholds) is
computed here, and ``tests/boards/test_maser_driver.py`` and the
testbenches hold it against the requirements.

SI units throughout.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import yaml

from hwcheck import spec

HERE = Path(__file__).resolve().parent
PENDING = yaml.safe_load((HERE / "_pending_basis.yaml").read_text(encoding="utf-8"))
LOADS = json.loads((HERE / "coil_loads.json").read_text(encoding="utf-8"))
BASIS = spec.load()


def basis(key: str):
    """A number of the design basis: the vendored key, or the pending one until it is vendored."""
    return BASIS[key] if key in BASIS else PENDING[key]["value"]


RAIL_V = basis("driver_linear_rail_V")
SHIM_CHANNELS = basis("shim_coil_channels_count")
SHIM_CURRENT_A = basis("shim_coil_current_max_A")
LOCK_CURRENT_A = basis("ele_lock_channel_current_max_A")
LOCK_T_PER_A = basis("lock_coil_T_per_A")
LOCK_RANGE_T = basis("lock_coil_range_T")
DISCRIMINATOR_NOISE = basis("lock_discriminator_noise_max_T_per_rtHz")
LOCK_CHANNEL = SHIM_CHANNELS + 1
CHANNELS = SHIM_CHANNELS + 1

# Limits of the rebuild plan (section 6.26, "plan"): they are in no key of the basis.
PLAN = {
    "resolution_max_A": 10e-6,
    "full_scale_error_max": 0.01,
    "phase_margin_min_deg": 45.0,
    "shim_stage_dissipation_max_W": 1.3,
    "lock_stage_dissipation_max_W": 2.0,
    "lock_noise_share_max": 1.0 / 3.0,
    "disabled_current_max_A": 1e-3,
    "fault_time_max_s": 10e-3,
}

# The converters: data sheets SLASEL1D (DAC80508) and SBAS794E (DAC80501), read 2026-12-29.
# The versions "M" power up at mid-scale with a gain of two: 0 to 2 x VREF, mid-scale = VREF.
DAC_BITS = 16
VREF_V = 2.5
DAC_SPAN_V = 2 * VREF_V
DAC_HEADROOM_V = 0.3  # to the supply at 10 mA, the largest value of the data sheet
RAIL_TOLERANCE = 0.05  # the supply has to stay within this share of the rail

# Tolerances (data sheets): the thin-film chips, the sense resistor, converter and reference.
TOLERANCE_PRECISION = 0.001
TOLERANCE_SENSE = 0.01  # taken out by the calibration of the channel, see DESIGN.md
DAC_ERROR = 0.001  # total unadjusted error of the DAC80508, of full scale
REFERENCE_ERROR = 0.001  # 2.4975 to 2.5025 V

CABLE_OHM = 0.1  # estimate: 0.6 m of twisted pair AWG 24 there and back
COPPER_TC = 0.00393  # per kelvin
COIL_WARMING_K = 30.0  # estimate, for the range of the coil resistance


@dataclasses.dataclass(frozen=True)
class Stage:
    """The values of one class of current stage (ohm, farad)."""

    name: str
    r_sense: float
    r_cmd: float  # from the converter, and from -VREF, to the summing node
    r_fb: float  # from the sense resistor to the summing node
    r_z: float
    c_z: float
    r_base: float
    r_bypass: float
    r_emitter: float
    r_m1: float
    r_m2: float
    r_x1: float
    r_x2: float
    r_x3: float
    c_x2: float
    c_x: float
    c_s: float

    @property
    def amps_per_volt(self) -> float:
        """Coil current per volt of the converter above mid-scale (magnitude).

        The coil current returns through the sense resistor with the two
        networks at the sense node in parallel: the coil carries what all
        three take.
        """
        v_sense = self.r_fb / self.r_cmd
        return v_sense * (1 / self.r_sense + 1 / self.r_fb + 1 / self.r_m1)

    @property
    def amps_per_count(self) -> float:
        return self.amps_per_volt * DAC_SPAN_V / 2**DAC_BITS

    @property
    def range_a(self) -> float:
        """The current at the end of the converter's range that the supply can always give."""
        usable = min(VREF_V, RAIL_V * (1 - RAIL_TOLERANCE) - DAC_HEADROOM_V / 5 - VREF_V)
        return self.amps_per_volt * usable

    @property
    def monitor_v_per_a(self) -> float:
        return self.r_m2 / self.r_m1 * self.r_fb / self.r_cmd / self.amps_per_volt


SHIM = Stage(
    name="shim",
    r_sense=1.0, r_cmd=20e3, r_fb=2320.0,
    r_z=2.4e3, c_z=3.3e-9,
    r_base=47.0, r_bypass=220.0, r_emitter=1.5,
    r_m1=10e3, r_m2=75e3,
    r_x1=20e3, r_x2=37.4e3, r_x3=4220.0, c_x2=1e-9, c_x=220e-9, c_s=100e-9,
)  # fmt: skip
LOCK = Stage(
    name="lock",
    r_sense=0.5, r_cmd=20e3, r_fb=2740.0,
    r_z=680e3, c_z=2.2e-9,
    r_base=47.0, r_bypass=100.0, r_emitter=0.68,
    r_m1=10e3, r_m2=64.9e3,
    r_x1=20e3, r_x2=18.7e3, r_x3=2550.0, c_x2=100e-9, c_x=1e-6, c_s=220e-9,
)  # fmt: skip
R_FILTER = 22e3  # from the summing node to its comparators
R_LEVEL = 10e3  # the two resistors that bring the monitor into the range of the processor
C_ADC = 10e-9
R_SNUB, C_SNUB = 100.0, 10e-9
R_TH_TOP, R_TH_BOTTOM = 41.2e3, 1e3
FAULT_WINDOW_V = VREF_V * R_TH_BOTTOM / (R_TH_TOP + R_TH_BOTTOM)


def stage(channel: int) -> Stage:
    return LOCK if channel == LOCK_CHANNEL else SHIM


def load(channel: int) -> tuple[float, float]:
    """Resistance (20 degC) and inductance of the coil of a channel."""
    node = LOADS["lock"] if channel == LOCK_CHANNEL else LOADS["shim"][channel - 1]
    ohm = BASIS["lock_coil_resistance_ohm"] if channel == LOCK_CHANNEL else node["resistance_20C_ohm"]
    return ohm, node["inductance_H"]


def rated_current(channel: int) -> float:
    return LOCK_CURRENT_A if channel == LOCK_CHANNEL else SHIM_CURRENT_A


def ohms(value: float) -> str:
    """A resistor value as the schematic and the simulator write it."""
    for factor, letter in ((1e6, "Meg"), (1e3, "k")):
        if value >= factor:
            return f"{value / factor:g}{letter}"
    return f"{value:g}"


def farads(value: float) -> str:
    for factor, letter in ((1e-6, "u"), (1e-9, "n"), (1e-12, "p")):
        if value >= factor * 0.999:
            return f"{value / factor:g}{letter}"
    raise ValueError(value)
