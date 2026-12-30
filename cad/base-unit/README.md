# cad/base-unit: panels, plates and the tether clamp of the base unit

Owner package: `hw-base-unit`

| | |
|---|---|
| Unit | base unit |
| State | seven made parts with STEP file and drawing, fourteen envelopes of bought parts, budgets; nothing has been built |
| Requirements to meet | REQ-SYS-005, REQ-SYS-006, REQ-SAF-008, REQ-RCV-009, REQ-EMI-005 |
| Interfaces | IF-04, IF-05 (`docs/wiring/interfaces.yaml`) |

| File | Holds |
|---|---|
| `base_unit_params.py` | the parameter library: sizes of the bought modules with their sources, places in the enclosure, features of the made parts |
| `_pending_basis.yaml` | numbers that the vendored design basis does not hold, each with the key it would have and its source |
| `generate_parts.py` | `front_panel`, `rear_panel`, `mounting_plate`, `deck_plate`, `deck_post`, `tether_clamp_base`, `tether_clamp_cap`: STEP file and drawing |
| `generate_envelopes.py` | outlines of the bought modules for the assembly (`cad/assemblies/base_unit`) |
| `generate_budget.py`, `budget.json` | power, pulses, converters, mass of the tether, mass and warming of the base unit |

## How it is put together

A bought aluminium enclosure of 4 rack units (Hammond RM4U1922VBK, 422 x 178 x 559 mm). Two metal levels, which never touch:

- **the mounting plate stands on protective earth.** It carries the transformer, the small bucking transformer and the four linear supplies, whose cases are class I, and the two capacitors;
- **the deck is the floating signal ground.** It stands on six plastic posts, 70 mm above the plate. The console in its shield box and the RF module hang under it; the gradient amplifier and the two boards of `hw-base-safety` stand on it.

The clamp of the tether is plastic and stands behind the front panel, so the braid does not touch the earthed panel. Service: with the top cover off, the boards on the deck are free; with the six screws of the posts out, the deck lifts with everything on it; the terminals of the two rear supplies face the back panel, 12 mm or more in front of the mains inlet.

**Room kept for `hw-base-safety`.** Trip board 100 x 125 mm and gain board 78 x 125 mm, 45 mm high above their spacers, each on spacers in four tapped M3 holes 4 mm inside its corners (`base_unit_params.reserved_board_holes`); a hole of 16.2 mm for a reset button, one of 22.3 mm for the stop button and three of 8 mm for lamps in the front panel; three insulated ports of 16 mm in the rear panel for IF-06, closed with plugs until they are used.

**There is no fan.** The average power is 47 W; the outer faces alone keep the box about 10 K above the room (estimate), and the covers are vented. At the highest estimate of the power, 113 W, it would be 24 K.

**The base unit weighs about 22 kg and has 42 L.** The system memo had estimated 7.9 kg and 9 L with switching supplies. Linear supplies, which put no converter near the receiver, are the reason.

## Not decided here

- The holes for the RF module: they come with the maker's drawing.
- The size of the bolt of the transformer: 8.5 mm is drawn, the data sheet that was read does not state it.
- The height of the heat sinks of the gradient amplifier: 72 mm above the board is assumed, 82 mm fit.

## When it is finished

A part of this folder is finished when its generator, its expectation file, its STEP file and its drawing pass the gate and a shop has quoted the drawing. **A machined part without a drawing or an exchange file is not finished**, and the gate says so. No quotation has been asked for yet.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
