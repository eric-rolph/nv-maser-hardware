# cad/maser-detect: collector of the spin-line light and the NMR micro-probe

Owner package: `hw-maser-detect`

| | |
|---|---|
| Unit | maser research module (collector); test equipment (micro-probe) |
| State | four made parts drawn, each with STEP file and drawing; three predictions with their scripts; nothing has been built or measured |
| Requirements to meet | REQ-LCK-003, REQ-SHM-003, REQ-SHM-004, REQ-MSR-006, REQ-MSR-007, REQ-MSR-008, REQ-ELE-005, REQ-LAS-001 |
| Interfaces | IF-06, IF-07, IF-09, IF-11 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. Design numbers come from the vendored design basis (`spec/design_basis.yaml`) through `detect_params.py`; numbers of the re-issued basis that the vendored copy does not hold yet stand in `_pending_basis.yaml` with their source.

## What is here

| File | Is |
|---|---|
| `detect_params.py` | sizes chosen here with their reason, data of bought parts with their source, access to the basis |
| `generate_collector.py` | `collector-body`: turned aluminium body that screws onto the free port of a beam tube and carries lens, filter and photodetector |
| `generate_probe.py` | `probe-former` (PCTFE, holds the capillary with its coil), `probe-stem` (glass-epoxy tube), `probe-stage-adapter` (clamp on the stage) |
| `analysis/detection_budget.py` | light on the detector, noise of the lock, resolution of the line width |
| `analysis/probe_precision.py` | coil, tank, field precision per point, drift and position of the micro-probe |
| `analysis/level_plan.py` | levels, noise and local oscillator of the microwave chain |

Each script writes `<name>.results.json` beside itself, with a fixed seed, in under a minute:

```bash
python cad/maser-detect/analysis/detection_budget.py
python cad/maser-detect/analysis/probe_precision.py
python cad/maser-detect/analysis/level_plan.py
```

The board of the micro-probe is `pcb/probe-tank`. Assembly and wiring: `docs/wiring/maser-detect.md`, `docs/wiring/micro-probe.md`, `docs/wiring/microwave-chain.md`.

## Assumed about parts that are not drawn yet

- **Free port of the beam tube** (`cad/maser-optics`): bore 30 H8, at least 12.5 mm deep, four M4 threads on a circle of 42 mm, on the axis of the bore of the magnet straight behind the dichroic, which turns the pump into the axis by reflection and passes the red light. Lens 80 to 130 mm from the diamond.
- **Stage** (`cad/maser-magnet` holds the magnet): the top plate takes two M6 screws 38 to 54 mm apart. The hole pattern of the stage was not read: UNVERIFIED.

## When it is finished

The models pass every case of the gate, the predictions meet the requirements with the margins of the tests in `tests/maser_detect`, and the two assumptions above are replaced by the drawings of their owners.
