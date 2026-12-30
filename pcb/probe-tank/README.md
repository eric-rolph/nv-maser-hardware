# pcb/probe-tank: tank and passive switch of the NMR micro-probe

Owner package: `hw-maser-detect`

| | |
|---|---|
| Unit | test equipment for the maser magnet |
| State | schematic, layout and fabrication set; nothing has been built or measured |
| Requirements to meet | REQ-SHM-003 |

One board of 172 mm x 10 mm that slides into the stem of the probe (`cad/maser-detect`). The front edge sits in the slot of the former and carries the capacitors that tune and match the coil; a 50 ohm line runs to the back, where the diode switch and two SMA jacks (TX, RX) stand outside the magnet. Wiring, tuning and use: [docs/wiring/micro-probe.md](../../docs/wiring/micro-probe.md).

The values come from `cad/maser-detect/analysis/probe_precision.py`, which also predicts the tuning; the board holds none of its own.

- **C3 is chosen on the bench.** The coil and the capacitors may be 5 % off; 33 to 150 pF at C3 bring the tank to the proton line.
- **C1 to C4 must be non-magnetic**: they stand 12 to 25 mm from the sample. The switch parts stand more than 90 mm outside the magnet and may be ordinary ones.

## When it is finished

The rules checks and the fabrication set pass, and the parts list `bom/test-equipment/micro-probe.csv` buys every part of the board.
