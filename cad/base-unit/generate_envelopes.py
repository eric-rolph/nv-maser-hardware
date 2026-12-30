"""Envelopes of the bought modules of the base unit, for the assembly.

Each is the outline of a bought part as its data sheet gives it, not a drawing to make
it from. Sizes and their sources stand in ``base_unit_params.py``.

    python generate_envelopes.py [--out-dir <folder>]
"""

import argparse
from pathlib import Path

import base_unit_params as p
from hwcheck import spec

HERE = Path(__file__).resolve().parent


def box(size, at=(0.0, 0.0, 0.0)) -> str:
    return "translate([{:.3f}, {:.3f}, {:.3f}]) cube([{:.3f}, {:.3f}, {:.3f}]);".format(*at, *size)


def cylinder(diameter: float, height: float) -> str:
    return f"cylinder(d = {diameter:.3f}, h = {height:.3f}, $fn = 96);"


def union(*parts: str) -> str:
    return "union() {\n" + "".join(f"  {part}\n" for part in parts) + "}"


def shell() -> str:
    """Side walls, top and bottom cover, open at both ends where the panels go."""
    outer = box((p.ENCLOSURE_W, p.INNER_D, p.ENCLOSURE_H), (-p.SIDE_T, 0.0, -p.COVER_T))
    inner = box((p.INNER_W, p.INNER_D + 2.0, p.INNER_H), (0.0, -1.0, 0.0))
    return "difference() {\n  " + outer + "\n  " + inner + "\n}"


def models() -> dict[str, tuple[str, str]]:
    board_x, board_y = p.GRADIENT_BOARD
    strip = 90.0  # terminal strip and fuse, along the face: estimate from the maker's drawing
    return {
        "enclosure_shell": ("Hammond RM4U1922VBK without its front and rear panel; the vents are not drawn", shell()),
        "supply_g5": (
            "Acopian supply in case G5, terminal strip and fuse on the face at y = 0",
            union(box(p.G5), box((strip, p.G5_TERMINALS + 1.0, 60.0), (20.0, -p.G5_TERMINALS, 5.0))),
        ),
        "supply_eb20": ("Acopian supply in case EB-20", box(p.EB20)),
        "transformer": ("Triad VPM240-1040, axis at the origin", cylinder(p.TOROID_D, p.TOROID_H)),
        "transformer_buck": ("Triad F-16X, feet and leads within its outline", box(p.BUCK)),
        "console_box": ("Hammond 1590D with the console inside", box(p.CONSOLE_BOX)),
        "rf_module": ("Tomco BTM00250-AlphaS, outline of a dealer page (UNVERIFIED)", box(p.RF_MODULE)),
        "gradient_amp": (
            "GPA-FHDO board with its heat sinks (height estimated)",
            union(
                box((board_x, board_y, p.GRADIENT_BOARD_T)),
                box((board_x - 30.0, 60.0, p.GRADIENT_BOARD_H), (15.0, 10.0, 0.0)),
            ),
        ),
        "capacitor": ("CDE CGS103U075V3C, lying along x, axis at the origin",
                      f"rotate([0, 90, 0]) {cylinder(p.CAPACITOR_D, p.CAPACITOR_L)}"),
        "isolator": ("MED MI 1005, computer side at the largest y", box(p.ISOLATOR)),
        "safety_board": ("room kept for the trip board of hw-base-safety", box(p.SAFETY_BOARD)),
        "gain_board": ("room kept for the gain board of hw-base-safety", box(p.GAIN_BOARD)),
        "mains_inlet": ("Schurter KM00.1105.11, the part behind the front face of the panel, with its terminals",
                        box((27.8, 36.0, 46.8))),
        "stop_button": ("EAO 84-5220.0020 behind the front face of the panel, axis along z", cylinder(22.0, 26.0 + p.PANEL_T)),
    }  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=HERE)
    out = parser.parse_args().out_dir
    basis_id = spec.load()["basis_id"]
    for name, (what, body) in models().items():
        text = f"// {what}.\n// Written by generate_envelopes.py; sizes in base_unit_params.py. Design basis {basis_id}.\n{body}\n"
        (out / f"{name}.scad").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
