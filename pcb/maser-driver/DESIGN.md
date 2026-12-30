# Driver board of the shim and lock coils: how it works and what its numbers rest on

Nothing here has been built or measured. Every number is one of three kinds: a **requirement**, from the design basis; a **model** value, from a script or testbench of this folder; or an **estimate**, with its reason.

## What it does

Nine linear current stages drive the eight series-wound shim modes (0.25 A, either sign; REQ-SHM-002) and the lock pair (0.6 A, either sign; REQ-ELE-001) of the maser magnet. They sit beside a NUCLEO-H753ZI, on one board of two copper layers. The same board takes in the discriminator of the field lock, gives out its modulation and gate, and reports the laser interlock chain. The [wiring page](../../docs/wiring/maser-controller.md) has every connection.

| | Shim channel | Lock channel | Asked |
|---|---|---|---|
| Rated current | 0.25 A | 0.6 A | REQ-SHM-002, REQ-ELE-001 |
| Range with a supply 5 % low (model) | 0.254 A | 0.600 A, 1.05 mT | 1.0 mT, REQ-LCK-001 |
| One count of the converter | 8.85 uA | 20.9 uA, 37 nT | 10 uA on the shim channels (plan) |
| Error of the current at full scale, circuit alone (model) | 0.05 % | 0.05 % | 1 % (plan) |
| Phase margin, smallest over all loads and currents (model) | 90 degrees | 82 degrees | 45 degrees (plan) |
| Crossover of the control loop (model) | 2.7 to 4.0 kHz; 92 Hz at zero current | 2.4 to 4.3 kHz; 1.3 kHz at zero current | above 10 Hz, REQ-LCK-003 |
| Dissipation of the stage at the rated current (model) | 1.16 W | 1.98 W | 1.3 W and 2.0 W (plan) |
| Field noise of the stage at 1 Hz (model) | - | 0.8 nT/rtHz | 133 nT/rtHz, a third of REQ-LCK-003 |
| Current while not armed, any code (model) | 0.06 mA | 0.12 mA | 1 mA (plan) |
| Time to shut off after an open / a shorted coil (model) | 0.13 / 1.1 ms | under 0.1 / 1.8 ms | 10 ms (plan) |

"Plan" is section 6.26 of the rebuild plan in the twin repository. Its limits are in no key of the basis; they stand in `PLAN` of `params.py`.

## The circuit

One stage, `stage()` in [circuit.py](circuit.py), serves all nine channels; only values differ.

- **Command.** The converters DAC80508M (channels 1 to 8) and DAC80501M (channel 9) have 16 bits. The versions M wake at mid-scale, 2.5 V, with their references on, before any firmware runs. An amplifier makes minus the reference, and two equal resistors add converter and minus-reference: mid-scale is zero current, and the noise and drift of the reference cancel there. The lock channel has a converter and a reference of its own.
- **Error amplifier.** Half of an OPA2197 holds the sum of command and sense voltage at zero. It integrates, with a zero placed at the time constant of the load.
- **Output pair.** MJD44H11 and MJD45H11 on +5 V and -5 V, without bias current. A resistor past the junctions carries the first few milliamperes, so the loop stays closed around zero current. It is slower there, and the table says so.
- **Current limit.** A small transistor senses each emitter resistor and takes the base drive away at about 0.43 A (shim) and 0.95 A (lock) (estimate: 0.65 V across the resistor at 25 degC; 0.53 V at 85 degC, which still leaves 0.35 A and 0.78 A).
- **Sense resistor.** It lies between the coil and ground, so what is measured is what returned from the coil. 0.25 V and 0.3 V at the rated currents: the read-back reaches 1.15 times the rated current before the converter of the processor ends (the old board saturated below its own range).
- **Read-back.** The other half of the OPA2197 multiplies the sense voltage; two resistors shift it into the range of the processor.

## Arming and faults

`ARM` comes from the processor and is pulled low on the board. Its rising edge sets a latch (74HCT74); latch **and** `ARM` make `ENABLE` (74AHCT1G08). While `ENABLE` is low, three 74HCT4053 short the integrators, so every output amplifier stands at zero volts and both transistors of every pair are off, whatever the converters say.

Two windows per channel watch for faults, with four comparators of an LM2901B:

1. **The coil against its expected resistance.** A bridge compares the voltage across coil and sense resistor with the read-back. It is balanced for a coil and cable of 3.0 ohm; a shorted coil unbalances it one way, an open one the other. A capacitor in the bridge does the same for the inductance, so that a step of the lock current is no fault.
2. **The summing node against zero.** It leaves zero whenever the loop has lost control: open coil, terminal shorted to ground, missing supply.

A further LM2901B watches the two rails (4.4 V). All outputs join one line. Any of them clears the latch, and the outputs go off without the processor. The latch comes up cleared.

What the detector cannot see: a short while less than 0.13 A (shim) or 0.2 A (lock) is commanded, and an open coil at zero command. The self test after arming covers this (wiring page).

A coil whose resistance is more than about 1.4 ohm from 3.0 ohm, cable included, would trip a shim channel at full current. The modes of today's winding table have 2.2 to 3.6 ohm at 20 degC, 4.0 ohm at most when 30 K warmer. **If the winding table changes, check `r_x2` in `params.py`.**

## Scale and calibration

| | Shim | Lock |
|---|---|---|
| Coil current per volt of the converter above 2.5 V | 0.11606 A | 0.27406 A |
| Read-back at the processor pin | 1.25 V + 3.748 V/A | 1.25 V + 1.622 V/A |

The resistors that set the ratios are 0.1 % parts, the converters and references 0.1 %: 0.4 % in the worst case. **The sense resistors are 1 % parts**; no 0.5 % part of 1 ohm in this size was found. Uncalibrated, a channel can be 1.4 % off. Measure each channel once with an ammeter in series with its coil and store its factor in the firmware (T-M10). The read-back uses the same sense resistor and cannot replace the ammeter. For the shims the absolute value matters little, because they are set from the width of the spin line; for the lock not at all, because the loop closes on the line itself.

Zero: offset of the amplifiers, mismatch of the resistors and leakage of the switch add up to a few tenths of a milliampere after arming.

## Loads

[coil_loads.py](coil_loads.py) computes resistance and inductance of the nine coils from the winding table in [_pending_basis.yaml](_pending_basis.yaml) and writes [coil_loads.json](coil_loads.json). The table is that of the running study S15 of the twin, rounded to whole turns; the exported table does not exist yet. Its inductance formula was checked against Maxwell's closed form for coaxial circles. The shape of the winding bundle is an estimate (60 % copper).

Two results do not fit the basis and are reported as change requests:

- **Power of the shim coils.** Wound as eight series modes, all at 0.25 A take 1.31 W; `shim_coil_power_max_W` says 0.41 W, which is the sum over 18 loops that each stay within 0.25 A. The board supplies either.
- **Time constant of the lock pair.** 6.2 mH and 2.9 ohm give 2.1 ms, against 2 ms at most in REQ-LCK-001. The memo's 5.4 mH leaves out the coupling of the two coils. It does not matter here: the stage drives current and is stable from 4.3 to 8.1 mH.

## Testbenches

`sim/generate_testbench.py` builds five schematics from `circuit.py` itself, so the circuit that is simulated is the one that is laid out. Device cards are in [pcb/_lib/models](../_lib/models/README.md), written from data sheets; none has been compared with a real part.

| Folder | What runs |
|---|---|
| `sim/drive` | all nine stages into their coils, from end to end of the range |
| `sim/loop_shim`, `sim/loop_lock` | control loop, opened at the sense line |
| `sim/noise` | noise of the lock stage with that of converter and reference |
| `sim/arming` | supplies rising, converters at both ends while not armed, arming, five faults |

Limits that are numbers of the basis are in the `hwcheck.yaml` of each folder (`::sim`). Those of the plan, the corners (85 degC, hot coil, supply 5 % low, all eight shim loads, lock inductance 30 % off) are in `tests/boards/test_maser_driver.py`.

## Layout

From the top edge down: coil terminals; NPN transistors on the +5 V band; emitter resistors; PNP transistors on the -5 V band; sense resistors and amplifiers; switches, converters and references; and the area above the processor board. The collectors of one kind share one net, so their tabs share one unbroken area of copper on the back, and the heat of a stage spreads over the whole width. Coil current runs in a loop of its own at the right side of each stage and enters the ground plane only at the sense resistor. The summing node of each stage is kept within its own block, over the ground plane and inside a ground pour.

**Order the board with 70 um (2 oz) copper on both sides**, 1.6 mm thick. Smallest gap 0.2 mm, smallest track 0.25 mm, smallest drill 0.3 mm.

[thermal.py](thermal.py) solves the board as a sheet that spreads heat and loses it to the air on both faces (heat transfer 10 W/m2K still, 25 W/m2K moving: estimates; air at 40 degC: estimate).

| Case | Heat | Hottest junction, still air | Hottest junction, moving air |
|---|---|---|---|
| every channel at its limit, all of one sign | 10.6 W | 116 degC | 91 degC |
| every channel at its limit, signs alternating | 10.6 W | 107 degC | 84 degC |
| shims at 0.4 of their limit, lock at half | 5.0 W | 82 degC | 70 degC |

The transistors may reach 150 degC. The board itself reaches 107 degC beside the lock stage in the worst case: mount it upright in the air of the module's fan and do not touch it in use.

## Making a change

```bash
python pcb/maser-driver/coil_loads.py                 # after a new winding table
python pcb/maser-driver/sim/generate_testbench.py     # after a change of circuit.py or params.py
python pcb/maser-driver/route_board.py                # after a change of a net or of layout.py; some minutes
python -m hwcheck regen pcb/maser-driver              # schematic, layout, fabrication set
```

`routes.json` holds the signal tracks that `route_board.py` found. The generator refuses it when placement or nets have changed since.

## Open points

- The winding table, the protocol file, the choice of discriminator and the plant of the lock were not exported when this was drawn. What was used instead, and from where, is in `_pending_basis.yaml` and on the wiring page.
- The input ranges of the microwave source for modulation and gate have not been read.
- The CD74HCT4053 sees 10 V in total, close to its rating of 10.5 V. The supplies must not exceed +-5.25 V; a diode in its negative supply takes 0.3 V off.
