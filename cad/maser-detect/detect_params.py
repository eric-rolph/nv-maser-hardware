"""Parameters of the detection chain, the microwave chain and the NMR micro-probe.

Three kinds of number, kept apart:

* numbers of the design basis, read by key with :func:`basis` (metres, tesla, ...);
* data of bought parts, in :data:`PARTS`, each with the page it was read from;
* choices of this package (sizes in millimetres), each with its reason.

Nothing here has been built or measured.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import yaml

from hwcheck import spec

HERE = Path(__file__).resolve().parent


@cache
def _sources():
    pending = HERE / "_pending_basis.yaml"
    values = {}
    if pending.is_file():
        values = yaml.safe_load(pending.read_text(encoding="utf-8"))["values"]
    return spec.load(), values


def basis(key: str):
    """The value of a key: from the re-issue where it is pending, else from the vendored basis."""
    vendored, pending = _sources()
    return pending[key] if key in pending else vendored.value(key)


def basis_id() -> str:
    return _sources()[0]["basis_id"]


# --- data of bought parts --------------------------------------------------------------
# evidence: "page" = maker's document opened; "summary" = figures of the maker's data sheet
# as a search returned them, the data sheet itself was not opened (UNVERIFIED);
# "estimate" = engineering estimate with its reason.
PARTS = {
    "detector": {
        "part": "Thorlabs PDA100A2",
        "gain_V_per_A": 1.5e4,  # 20 dB setting into high impedance
        "bandwidth_Hz": 8.0e5,
        "output_noise_V_rms": 219e-6,  # over that bandwidth
        "output_max_V": 10.0,
        "active_diameter_mm": 9.8,
        "sensor_depth_mm": 3.3,
        "body_mm": (70.9, 49.8, 22.5),
        "evidence": "page: maker's manual, rev A of 2017-12-27, chapter 6",
    },
    "responsivity_A_per_W": {
        "value": 0.42,
        "evidence": "estimate: 0.72 A/W at 960 nm (manual) scaled by wavelength to 700 nm is "
        "0.52; 0.42 allows for the curve of the manual, which is a drawing",
    },
    "filter": {
        "part": "Thorlabs FELH0650",
        "transmission": 0.95,
        "cut_on_nm": 650.0,
        "blocking_od": 5.0,
        "diameter_mm": 25.0,
        "evidence": "page for cut-on and diameter; transmission and blocking UNVERIFIED",
    },
    "lens": {
        "part": "Thorlabs AC254-030-B",
        "focal_mm": 30.0,
        "diameter_mm": 25.4,
        "clear_fraction": 0.9,
        "transmission": 0.98,
        "evidence": "page for focal length and diameter; clear aperture estimate",
    },
    "rf_lna": {
        "part": "Mini-Circuits ZFL-500LN+",
        "gain_dB": 24.0,
        "noise_figure_dB": 2.9,
        "p1dB_out_dBm": 5.0,
        "evidence": "summary",
    },
    "x_lna": {
        "part": "Mini-Circuits ZX60-06183LN+",
        "gain_dB": 20.0,
        "noise_figure_dB": 2.8,
        "evidence": "summary, data sheet revision D",
    },
    "mixer": {
        "part": "Mini-Circuits ZX05-153LH-S+",
        "conversion_loss_dB": 6.6,
        "lo_dBm": 10.0,
        "lo_rf_isolation_dB": 36.0,
        "band_Hz": (3.2e9, 15.0e9),
        "evidence": "page for band and level 10; loss and isolation summary (typical)",
    },
    "circulator": {
        "part": "DiTom D3C8012",
        "loss_dB": 0.4,
        "isolation_dB": 20.0,
        "band_Hz": (8.0e9, 12.4e9),
        "evidence": "page for the band; loss and isolation summary",
    },
    "isolator": {
        "part": "DiTom D3I8012",
        "loss_dB": 0.5,
        "isolation_dB": 20.0,
        "vswr": 1.25,
        "band_Hz": (8.0e9, 12.4e9),
        "evidence": "page for the band; loss, isolation and match summary (limits)",
    },
    # Match at 9.8 GHz of the parts on both sides of the maser: no page gives it
    "return_loss_dB": {
        "amplifier_and_mixer": 10.0,
        "circulator_vswr": 1.25,
        "evidence": "estimate: ordinary for such modules; the circulator like the isolator of "
        "the same series",
    },
    "relay": {
        "part": "Mini-Circuits MTS-18XL-B+",
        "loss_low_band_dB": 0.1,
        "loss_x_band_dB": 0.25,
        "isolation_dB": 76.0,
        "evidence": "page for type and band; summary: 0.1 to 0.45 dB, 76 to 100 dB",
    },
    "coupler": {
        "part": "Mini-Circuits ZUDC20-06183-S+",
        "coupling_dB": 20.0,
        "loss_dB": 0.6,
        "evidence": "page for coupling and band; through loss estimate",
    },
    "splitter": {
        "part": "Mini-Circuits ZX10-2-183-S+",
        "loss_dB": 3.9,
        "evidence": "page for type and band; loss estimate (3.0 plus 0.9)",
    },
    "synthesiser": {
        "part": "Windfreak SynthHD v2",
        "max_dBm": 20.0,
        "max_Hz": 15.0e9,
        "reference_Hz": (10.0e6, 100.0e6),
        "external_fm_max_Hz": 10.0e3,
        "evidence": "page",
    },
    "lowpass": {
        "part": "Mini-Circuits BLP-5+",
        "loss_dB": 0.5,
        "evidence": "page for the corner of 5 MHz; loss estimate",
    },
    "cable_x_band_dB": {"value": 0.7, "evidence": "estimate for 0.3 m of 0.086 inch hand-formable"},
}

# --- collection optics (cad/maser-detect/collector-body) -------------------------------
# Interface to the beam tube of hw-maser-module, which is not drawn yet: ASSUMPTION. The
# collector sits on the axis of the bore, behind the dichroic: the dichroic turns the green
# pump into the axis by reflection and passes the red light straight on.
PORT_BORE_MM = 30.0  # bore of the free port that the spigot enters
PORT_SCREW_PCD_MM = 42.0
PORT_SCREW_COUNT = 4
PORT_SCREW_CLEARANCE_MM = 4.5  # M4
DIAMOND_TO_LENS_MM = 100.0  # 44 mm to the end of the heat stem, the rest for the dichroic tube

COLLECTOR = {
    "spigot_od": 29.95,  # slides into the bore of 30 H8
    "spigot_length": 12.0,  # overlap; the basis asks for laser_joint_overlap_min_m
    "spigot_id": 24.0,
    "flange_od": 52.0,
    "flange_thickness": 6.0,
    "body_od": 34.0,
    "length": 40.0,  # from the flange face to the detector
    "shoulder_z": 3.0,  # the lens rests here
    "aperture": 23.5,
    "thread_bore": 25.7,  # tap drill of the thread 1.035 inch - 40 (SM1)
}
LENS_PLANE_Z_MM = 9.0  # principal plane of the lens behind the flange face, set with the rings
DETECTOR_GAP_MM = 1.7  # locking ring between collector and detector housing

# --- lock-in and drive of the spin line ------------------------------------------------
MODULATION_HZ = 1000.0  # five periods in one update of 200 Hz; below the 10 kHz of the source
SIGNAL_TARGET_V = 3.0  # full scale of the controller input after its divider

# --- NMR micro-probe -------------------------------------------------------------------
# Axis z is the axis of the bore, with the centre of the coil at 0. B0 lies across it, so
# the field of the coil is always perpendicular to B0.
PROBE = {
    # capillary: Narishige G-1.5, borosilicate, 1.5 mm outside, 0.9 mm inside (page read)
    "capillary_od": 1.5,
    "capillary_id": 0.9,
    "capillary_length": 13.0,
    "water_column": 3.0,  # ends outside the coil of 2 mm, so that they do not broaden the line
    "coil_turns": 10,
    "coil_length": 2.0,
    "wire": 0.1,
    "lead_spacing": 5.0,  # of the two holes in the former and in the board
}
FORMER = {  # PCTFE: no protons, non-magnetic, keeps its size
    "nose_od": 13.0,
    "nose_length": 12.0,  # half on each side of the coil centre
    "bay_length": 5.0,  # window in which the coil hangs free
    "bay_width": 6.0,
    "capillary_hole": 1.55,
    "lead_hole": 1.0,
    "spigot_od": 10.9,
    "spigot_length": 10.0,
    "slot_width": 1.8,  # takes the front edge of the board
    "slot_depth": 7.5,
}
STEM = {"od": 13.0, "id": 11.0, "length": 150.0}  # glass-epoxy tube
BOARD = {
    "width": 10.0,
    "length": 172.0,  # 22 mm stand out of the stem
    "thickness": 1.6,
    # Copper between the coil and the tank, from the front edge of the board; the
    # generator of pcb/probe-tank places the parts here and the tank model counts it.
    "coil_holes_at": 2.0,
    "plane_from": 4.0,
    "tank_chips_at": (5.5, 9.0, 12.5),  # C1, C2, C3
    "bar_width": 1.0,
}


def lead_paths() -> tuple[list, list]:
    """The two leads as drawn, coil to board, as points (x, z) in millimetres.

    The near lead starts at the back end of the coil, the far one at its front end on the
    other side. Both cross the bay to their holes in the former and run straight to the
    holes L1 of the board, whose front edge stands on the ground of the slot.
    """
    side, end = PROBE["lead_spacing"] / 2, PROBE["coil_length"] / 2
    start = (PROBE["capillary_od"] + PROBE["wire"]) / 2
    bay = FORMER["bay_length"] / 2
    holes = board_edge_z() + BOARD["coil_holes_at"]
    near = [(start, end), (side, bay), (side, holes)]
    far = [(-start, -end), (-side, bay), (-side, holes)]
    return near, far


def board_edge_z() -> float:
    """Front edge of the board, from the centre of the coil."""
    return FORMER["nose_length"] / 2 + FORMER["spigot_length"] - FORMER["slot_depth"]


ADAPTER = {  # aluminium, on the top plate of the stage
    "base": (70.0, 8.0, 40.0),  # x, y (up), z
    "block_width": 26.0,
    "height": 36.0,
    "axis_height": 20.0,
    "bore": 13.05,
    "slit": 1.5,
    "clamp_height": 31.0,
    "clamp_clearance": 4.5,  # M4
    "clamp_tap": 3.3,
    "slot_width": 6.6,  # M6
    "slot_length": 8.0,  # between the ends of travel of the screw
    "slot_pitch": 46.0,  # so two screws 38 to 54 mm apart fit; the holes of the stage are UNVERIFIED
    "z": 100.0,  # front face, from the coil centre: 64 mm outside the magnet
}
