"""The shim and lock driver board against the limits of the rebuild plan.

The case ``::sim`` of the gate holds a testbench to numbers of the design
basis only. The limits of the plan for this board (resolution, phase margin,
dissipation, behaviour while disabled, time to flag a fault) are in no key of
the basis; they stand in ``PLAN`` of ``pcb/maser-driver/params.py``, and the
tests here run the same testbenches against them.
"""

from __future__ import annotations

import functools
import importlib
import sys
from pathlib import Path

import pytest

from hwcheck import sim
from hwcheck.core import Context, ToolMissing
from hwcheck.pytest_plugin import require_tools

BOARD = Path(__file__).resolve().parents[2] / "pcb" / "maser-driver"


def load(name: str):
    """A module of the board's folder."""
    if str(BOARD) not in sys.path:
        sys.path.insert(0, str(BOARD))
    return importlib.import_module(name)


p = load("params")
PLAN = p.PLAN
SHIMS = list(range(1, p.SHIM_CHANNELS + 1))
LOCK = p.LOCK_CHANNEL


@pytest.fixture(scope="module")
def bench(repo, request):
    """``bench("drive", commands, names)`` -> the values that ngspice printed for the names."""
    with Context(repo, require_tools=require_tools(request.config)) as ctx:
        try:
            ctx.tools.command("ngspice")
            ctx.tools.command("kicad-cli")
        except ToolMissing as exc:
            if ctx.require_tools:
                pytest.fail(str(exc))
            pytest.skip(str(exc))

        @functools.cache
        def netlist(name: str) -> str:
            path = sim.export_netlist(ctx, BOARD / "sim" / name / f"{name}_tb.kicad_sch")
            text = path.read_text(encoding="utf-8")
            # The export copies the project into scratch, which the next export empties.
            for library in (repo / sim.MODELS_DIR).glob("*.lib"):
                text = "\n".join(
                    f'.include "{library.as_posix()}"'
                    if line.startswith(".include") and line.rstrip('"').endswith("/" + library.name)
                    else line
                    for line in text.split("\n")
                )
            return text

        def run(name: str, commands: list[str], names: list[str]) -> dict[str, float]:
            path = ctx.scratch("boards") / "deck.cir"
            text = sim.deck(netlist(name), [*commands, *(f"print {n}" for n in names)], [])
            path.write_text(text, encoding="utf-8", newline="\n")
            output = sim.simulate(ctx, path)
            found = {n: sim.measured(output, n) for n in names}
            missing = [n for n, value in found.items() if value is None]
            assert not missing, f"ngspice gave no value for {missing}:\n{output[-2000:]}"
            return found

        yield run


def command_volts(channel: int, amps: float) -> float:
    return p.VREF_V + amps / p.stage(channel).amps_per_volt


# --------------------------------------------------------------------------- #
# range, resolution, linearity
# --------------------------------------------------------------------------- #


def test_one_count_of_a_shim_channel_is_at_most_10_uA():
    assert p.SHIM.amps_per_count <= PLAN["resolution_max_A"]


def test_the_range_that_a_low_supply_leaves_covers_the_rated_currents():
    assert p.SHIM.range_a >= p.SHIM_CURRENT_A
    assert p.LOCK.range_a >= p.LOCK_CURRENT_A
    assert p.LOCK.range_a * p.LOCK_T_PER_A >= p.LOCK_RANGE_T


def test_full_scale_into_every_coil_is_within_one_per_cent_of_the_design(bench):
    channels = [*SHIMS, LOCK]
    commands = ["dc v1 0.31 4.70 0.01"]
    for n in channels:
        commands += [f"meas dc hi{n} find vm{n}#branch at=4.69", f"meas dc lo{n} find vm{n}#branch at=0.31"]  # fmt: skip
    got = bench("drive", commands, [f"{side}{n}" for n in channels for side in ("hi", "lo")])
    for n in channels:
        design = p.stage(n).amps_per_volt * (4.69 - p.VREF_V)
        assert abs(got[f"hi{n}"] / design - 1) <= PLAN["full_scale_error_max"], n
        assert abs(got[f"lo{n}"] / -design - 1) <= PLAN["full_scale_error_max"], n


def test_the_tolerances_of_the_parts():
    """Worst case, all errors at their limits with the same sign.

    What cannot be calibrated away in one measurement stays inside 1 % with
    room to spare; the sense resistor adds its own 1 %, which the calibration
    of the channel removes (DESIGN.md states the two numbers apart).
    """
    fixed = 2 * p.TOLERANCE_PRECISION + p.DAC_ERROR + p.REFERENCE_ERROR
    assert fixed <= 0.5 * PLAN["full_scale_error_max"]
    assert fixed + p.TOLERANCE_SENSE <= 0.015


def test_the_stages_are_linear_to_a_part_in_a_thousand(bench):
    channels = (3, LOCK)
    commands = ["dc v1 0.31 4.70 0.01"]
    for n in channels:
        gain = p.stage(n).amps_per_volt
        commands += [f"let dev{n} = abs(vm{n}#branch - {gain!r}*(v(code)-{p.VREF_V}))", f"meas dc worst{n} max dev{n}"]  # fmt: skip
    got = bench("drive", commands, [f"worst{n}" for n in channels])
    for n in channels:
        assert got[f"worst{n}"] <= 1e-3 * p.stage(n).amps_per_volt * p.VREF_V


@pytest.mark.parametrize("name,channel", [("loop_shim", 3), ("loop_lock", LOCK)])
def test_the_rated_current_is_reached_hot_and_with_the_supply_5_per_cent_low(bench, name, channel):
    ohm = p.load(channel)[0] * (1 + p.COPPER_TC * p.COIL_WARMING_K) + p.CABLE_OHM
    rail = p.RAIL_V * (1 - p.RAIL_TOLERANCE)
    amps = p.rated_current(channel)
    got = bench(
        name,
        [
            "option temp=85",
            f"alter vp dc={rail}",
            f"alter vn dc={-rail}",
            f"alter rl{channel} = {ohm}",
            f"alter v1 dc={command_volts(channel, amps)}",
            "op",
            f"let const.up = vm{channel}#branch",
            f"alter v1 dc={command_volts(channel, -amps)}",
            "op",
            f"let const.down = -vm{channel}#branch",
        ],
        ["const.up", "const.down"],
    )
    assert min(got.values()) >= amps * (1 - PLAN["full_scale_error_max"])


# --------------------------------------------------------------------------- #
# stability and noise
# --------------------------------------------------------------------------- #


def margins(bench, name: str, channel: int, ohm: float, henry: float) -> list[tuple[float, float]]:
    """``(crossover in hertz, phase margin in degrees)`` at five currents from end to end."""
    commands, names = [f"alter rl{channel} = {ohm}", f"alter l{channel} = {henry}"], []
    for index, share in enumerate((-1.0, -0.1, 0.0, 0.1, 1.0)):
        volts = command_volts(channel, share * p.rated_current(channel))
        commands += [
            f"alter v1 dc={volts}",
            "ac dec 40 1 10Meg",
            f"let t = -v(ret_{channel})/v(retf_{channel})",
            "let tdb = db(t)",
            "let tph = 180/pi*cph(t)",
            f"meas ac cross{index} when tdb=0 fall=last",
            f"meas ac phase{index} find tph when tdb=0 fall=last",
            f"let const.c{index} = cross{index}",
            f"let const.a{index} = phase{index}",
        ]
        names += [f"const.c{index}", f"const.a{index}"]
    got = bench(name, commands, names)
    return [(got[f"const.c{i}"], 180.0 + got[f"const.a{i}"]) for i in range(5)]


@pytest.mark.parametrize("channel", SHIMS)
def test_phase_margin_of_every_shim_channel(bench, channel):
    ohm, henry = p.load(channel)
    for crossover, margin in margins(bench, "loop_shim", 3, ohm + p.CABLE_OHM, henry):
        assert margin >= PLAN["phase_margin_min_deg"], (crossover, margin)


@pytest.mark.parametrize("factor", [0.7, 1.0, 1.3])
def test_phase_margin_of_the_lock_channel_with_its_inductance_30_per_cent_off(bench, factor):
    ohm, henry = p.load(LOCK)
    for crossover, margin in margins(bench, "loop_lock", LOCK, ohm + p.CABLE_OHM, henry * factor):
        assert margin >= PLAN["phase_margin_min_deg"], (crossover, margin)


def test_the_lock_stage_takes_at_most_a_third_of_the_discriminator_noise(bench):
    got = bench(
        "noise",
        ["alter v1 dc=3.6", f"noise v(ret_{LOCK}) v1 dec 1 1 1k", "let const.d = noise1.onoise_spectrum[0]"],  # fmt: skip
        ["const.d"],
    )
    field = got["const.d"] / p.LOCK.r_sense * p.LOCK_T_PER_A
    assert field <= PLAN["lock_noise_share_max"] * p.DISCRIMINATOR_NOISE


# --------------------------------------------------------------------------- #
# dissipation
# --------------------------------------------------------------------------- #


def dissipation(bench, name: str, channel: int, ohm: float, amps: float) -> float:
    """What the supplies give less what the coil and its cable take: stage, monitor and reference."""
    got = bench(
        name,
        [
            f"alter rl{channel} = {ohm + p.CABLE_OHM}",
            f"alter v1 dc={command_volts(channel, amps)}",
            "op",
            f"let w = -{p.RAIL_V}*vp#branch + {p.RAIL_V}*vn#branch - vm{channel}#branch^2*{ohm + p.CABLE_OHM}",
        ],
        ["w"],
    )
    return got["w"]


def test_dissipation_of_a_shim_stage(bench):
    softest = min(p.load(n)[0] for n in SHIMS)
    for sign in (1, -1):
        assert dissipation(bench, "loop_shim", 3, softest, sign * p.SHIM_CURRENT_A) <= PLAN["shim_stage_dissipation_max_W"]  # fmt: skip


def test_dissipation_of_the_lock_stage(bench):
    for sign in (1, -1):
        assert dissipation(bench, "loop_lock", LOCK, p.load(LOCK)[0], sign * p.LOCK_CURRENT_A) <= PLAN["lock_stage_dissipation_max_W"]  # fmt: skip


# --------------------------------------------------------------------------- #
# power-up, arming and faults
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def course(bench):
    """The run of the arming testbench: currents before arming, faults and the time to each."""
    g = load_testbenches()
    channels = (g.SOFTEST, g.STIFFEST, LOCK)
    before = g.ARMED_AT - 1e-4
    commands, names = [f"tran 20u {max(g.FAULTS.values()) + 0.03} 0 20u"], []

    def meas(name: str, what: str) -> None:
        commands.append(f"meas tran {name} {what}")
        names.append(name)

    for n in channels:
        meas(f"off_hi{n}", f"max vm{n}#branch from=0 to={before}")
        meas(f"off_lo{n}", f"min vm{n}#branch from=0 to={before}")
        meas(f"on{n}", f"find vm{n}#branch at={g.FAULTS['open_shim'] - 1e-3}")
    meas("trip_before", f"find v(trip) at={before}")
    meas("fault_healthy", f"min v(fault_n) from={g.ARMED_AT + 1e-4} to={g.FAULTS['open_shim'] - 1e-4}")  # fmt: skip
    for name, at in g.FAULTS.items():
        meas(f"armed_{name}", f"find v(trip) at={at - 1e-3}")
        meas(f"t_{name}", f"when v(trip)=2.5 rise=1 td={at}")
        meas(f"after_{name}", f"max vm{LOCK}#branch from={at + p.PLAN['fault_time_max_s']} to={at + g.REPAIR}")  # fmt: skip
    meas("peak", f"max vm{LOCK}#branch from=0")
    return bench("arming", commands, names)


def load_testbenches():
    if str(BOARD / "sim") not in sys.path:
        sys.path.insert(0, str(BOARD / "sim"))
    return importlib.import_module("generate_testbench")


def test_no_output_carries_a_milliampere_before_it_is_armed(course):
    """Supplies rising, converters at mid-scale and at both ends of their range, the arming line low."""
    worst = max(abs(value) for name, value in course.items() if name.startswith("off_"))
    assert worst <= PLAN["disabled_current_max_A"]
    assert course["trip_before"] > 2.5, "the latch must come up tripped"


def test_arming_gives_the_commanded_current_and_no_false_fault(course):
    g = load_testbenches()
    for n in (g.SOFTEST, g.STIFFEST, LOCK):
        design = p.stage(n).amps_per_volt * 0.6 * p.SHIM_CURRENT_A / p.SHIM.amps_per_volt
        assert course[f"on{n}"] == pytest.approx(design, rel=PLAN["full_scale_error_max"])
    assert course["fault_healthy"] > 2.0


@pytest.mark.parametrize("fault", ["open_shim", "short_shim", "open_lock", "short_lock", "ground_lock"])  # fmt: skip
def test_a_fault_trips_the_latch_within_10_ms_and_the_currents_fall(course, fault):
    at = load_testbenches().FAULTS[fault]
    assert course[f"armed_{fault}"] < 0.5, "armed before the fault"
    assert 0 <= course[f"t_{fault}"] - at <= PLAN["fault_time_max_s"]
    # The lock coil itself lets its current decay with its own time constant, shorted or grounded.
    assert abs(course[f"after_{fault}"]) <= 0.01 * p.LOCK_CURRENT_A
