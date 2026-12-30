# pcb/maser-driver: driver board of the shim and lock coils

Owner package: `hw-maser-driver`

| | |
|---|---|
| Unit | maser research module |
| State | **unfinished**: schematic and testbenches are written; the signal tracks are not all routed, there is no fabrication set, and nobody has reviewed the board. Do not order it |
| Requirements to meet | REQ-ELE-001, REQ-SHM-002, REQ-SHM-007, REQ-LCK-001, REQ-LCK-003 |
| Interfaces | IF-10 (`docs/wiring/interfaces.yaml`) |

Only the owner package writes in this folder. Every requirement comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured; the few numbers it does not hold yet are in `_pending_basis.yaml`, each with its source.

Nine linear current stages for the eight shim modes and the lock pair of the maser magnet, on the NUCLEO-H753ZI, with read-back, a latch that the processor arms, and fault detection that acts without the processor. No Hall sensor (REQ-SHM-007).

| File | Holds |
|---|---|
| [DESIGN.md](DESIGN.md) | how it works, scale, limits, results, open points: read this first |
| `params.py`, `circuit.py`, `nucleo.py` | values, circuit, pins of the processor board |
| `layout.py`, `boardext.py` | placement, copper areas, high-current tracks; holes and legends |
| `router.py`, `route_board.py`, `routes.json` | the signal tracks and the program that finds them |
| `generate_board.py` | writes `maser_driver.kicad_sch`, `.kicad_pcb`, `.kicad_pro` and their library |
| `fab/` | the fabrication set, exported from the layout |
| `sim/` | five testbenches, built from the same circuit |
| `coil_loads.py`, `coil_loads.json` | resistance and inductance of the nine coils |
| `thermal.py`, `thermal_results.json` | temperatures at full output |

Connections: [docs/wiring/maser-controller.md](../../docs/wiring/maser-controller.md). Parts: [bom/maser-module/driver.csv](../../bom/maser-module/driver.csv), with the sourcing notes in [docs/sourcing/maser-driver.md](../../docs/sourcing/maser-driver.md).

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
