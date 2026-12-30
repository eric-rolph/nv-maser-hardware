"""The committed layout of the shim and lock driver board against its wiring page and its models."""

from __future__ import annotations

import importlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest

from hwcheck import netlist, spec

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / "pcb" / "maser-driver"
PAGE = ROOT / "docs" / "wiring" / "maser-controller.md"


def load(name: str):
    if str(BOARD) not in sys.path:
        sys.path.insert(0, str(BOARD))
    return importlib.import_module(name)


def children(node: list, name: str) -> list[list]:
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


@pytest.fixture(scope="module")
def layout_file() -> list:
    return netlist.parse_sexpr((BOARD / "maser_driver.kicad_pcb").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def nets(layout_file) -> dict[tuple[str, str], str]:
    """``(reference, pad) -> net`` of the committed board file."""
    found = {}
    for footprint in children(layout_file, "footprint"):
        ref = next(q[2] for q in children(footprint, "property") if q[1] == "Reference")
        for pad in children(footprint, "pad"):
            for net in children(pad, "net"):
                found[(ref, pad[1])] = net[2]
    return found


CONNECTORS = {"CN11": "J1", "CN12": "J2"}


def test_wiring_page_pin_list_and_layout_agree(nets):
    nucleo = load("nucleo")
    text = PAGE.read_text(encoding="utf-8")
    row = re.compile(r"^\| `(\w+)` \| (\w+) \| (CN1[12]) \| (\d+) \| (\w+) \| (in|out) \|$", re.M)
    page = {m[1]: (m[2], m[3], int(m[4]), m[5], m[6]) for m in row.finditer(text)}
    assert page == nucleo.SIGNALS
    on_board = {
        (connector, int(pad)): net
        for connector, ref in CONNECTORS.items()
        for (r, pad), net in nets.items()
        if r == ref
    }
    expected = {(c, n): name for name, (_, c, n, *_) in nucleo.SIGNALS.items()}
    expected |= {pin: net for net, pins in nucleo.SUPPLIES.items() for pin in pins}
    assert on_board == expected


def test_no_signal_uses_a_pin_that_the_processor_board_needs_itself():
    nucleo = load("nucleo")
    text = PAGE.read_text(encoding="utf-8")
    paragraph = text[text.index("**Pins that the processor board uses itself") :].split("\n", 1)[0]
    paragraph = paragraph.replace("PA8 to PA12", "PA8, PA9, PA10, PA11, PA12")
    taken = set(re.findall(r"\bP[A-H]\d+\b", paragraph))
    assert len(taken) >= 20
    assert not taken & {pin for pin, *_ in nucleo.SIGNALS.values()}


def test_every_channel_ends_at_its_terminal_and_its_converter(nets):
    p = load("params")
    outputs = ["2", "3", "4", "5", "8", "9", "10", "11"]
    for n in range(1, p.CHANNELS + 1):
        assert nets[(f"J{n}01", "1")] == f"RET_{n}"
        assert nets[(f"J{n}01", "2")] == f"OUT_{n}"
        converter = ("U2", "2") if n == p.LOCK_CHANNEL else ("U1", outputs[n - 1])
        assert nets[converter] == f"DAC_{n}"


def test_the_board_has_the_two_copper_layers_of_the_basis(layout_file):
    p = load("params")
    layers = [entry[1] for entry in children(layout_file, "layers")[0][1:] if entry[1].endswith(".Cu")]  # fmt: skip
    assert len(layers) == p.basis("ele_driver_board_layer_count") == 2


def test_the_converters_are_the_versions_that_wake_at_mid_scale(layout_file):
    """The letter M of the part number: mid-scale at power-up, gain two (data sheets of both parts)."""
    numbers = {}
    for footprint in children(layout_file, "footprint"):
        fields = {q[1]: q[2] for q in children(footprint, "property")}
        numbers[fields["Reference"]] = fields.get("MPN", "")
    assert numbers["U1"].startswith("DAC80508M") and not numbers["U1"].startswith("DAC80508MC")
    assert numbers["U2"].startswith("DAC80501M")


def test_pending_numbers_agree_with_the_basis_once_it_holds_them():
    p = load("params")
    basis = spec.load(ROOT)
    for name, entry in p.PENDING.items():
        if isinstance(entry, dict) and name in basis:
            assert math.isclose(float(basis[name]), float(entry["value"])), name


@pytest.mark.parametrize("script", ["coil_loads.py", "thermal.py"])
def test_the_committed_results_are_those_of_the_model(script):
    done = subprocess.run(
        [sys.executable, str(BOARD / script), "--check"], capture_output=True, text=True, timeout=250
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_models_are_validated_and_no_junction_gets_too_hot():
    loads = json.loads((BOARD / "coil_loads.json").read_text(encoding="utf-8"))
    assert all(abs(v) < 1e-6 for v in loads["validation"].values())
    heat = json.loads((BOARD / "thermal_results.json").read_text(encoding="utf-8"))
    assert abs(heat["validation"]["rod_against_closed_form_relative"]) < 0.005
    for result in heat["results"]:
        assert abs(result["heat_balance_error"]) < 1e-3
        assert result["junction_max_C"] <= 125.0, result["case"]
