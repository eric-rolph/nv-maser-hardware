# pcb/gradient-amp: gradient amplifier, an open design built with changes

Owner package: `hw-base-unit`

| | |
|---|---|
| Unit | base unit |
| State | the design is pinned, its files are checked against a manifest, one channel is simulated into the load of the head; nothing has been built |
| Requirements to meet | REQ-GRD-003, REQ-GRD-004 |
| Interfaces | IF-04 (`docs/wiring/interfaces.yaml`) |

The amplifier is the published GPA-FHDO, four channels, of which the base unit fits two. It is **a made item**: no assembled product was found. This folder holds what the project adds; the design files stay in their own repository ([third_party/README.md](../../third_party/README.md)).

| File | Holds |
|---|---|
| `manifest.json`, `check_upstream.py` | every file of the pinned commit that a builder needs (Gerber and drill files, parts list, schematic, layout, licences, guide) with its hash; the script checks GitHub or a clone |
| `gradient_channel.py` | one channel as a circuit, read from page `GPA_dortmund_2` of the schematic, with the changes below |
| `sim/`, `sim_limit/` | the two testbenches that the gate runs: the operating current, and a command beyond the hardware limit |
| `gradient_characterise.py`, `results.json` | rise time, overshoot, phase margin and dissipation over both windings, two temperatures, the rail as it sags and the tolerance of the damping capacitor |

`bom/base-unit/gradient-amp.csv` has every line of the published parts list with a status, and the added parts.

## What is changed, and why

| Part | Published | Here | Why |
|---|---|---|---|
| C63, C64, C83, C84 (damping, two fitted channels) | 1 nF | 470 pF, C0G, 5 % | with 1 nF the load of the head reaches the operating current after 58 to 60 us; with 470 pF after 25 to 27.5 us (limit 30 us) |
| R69, R72, R97, R100 | 10 kohm | 3.3 kohm, 1 % | 3.76 A per volt instead of 2.5; full scale 9.4 A instead of 6.25 A |
| pin 8 of each OPA549 (current limit) | tied to the negative supply: 10.0 A nominal | lifted, 820 ohm to the negative supply: 9.02 A nominal | with a tolerance of 10 % the published wiring may pass 11 A; with the resistor 8.1 to 9.9 A (next paragraph) |
| C20, C22 (supply rail) | 22 uF 25 V in the parts list of version 1.2 | 4.7 uF 50 V, as in the KiCad schematic of the same commit | the rail is 28 V |
| channels | four | two: U23, U24, U25 with X9 (DAC 0, along B0) and U17, U18, U19 with X7 (DAC 1, across B0) | less idle power; U8 to U13 and their parts stay empty |

**The tolerance of the current limit is an assumption until it is measured.** The data sheet gives 0.5 A at most, for a limit of 5 A (7.5 kohm) at 25 C, and nothing for another setting. The limit is the product of a gain, a reference and a resistor, so the error is carried over here as a fraction, 10 %. The other reading of the data sheet, an offset of 0.25 A (its note on low limits) and 5 % for the rest, gives 0.70 A at this setting, which is less. A resistor of 487 ohm (9.40 A) would fail in both readings: 10.3 and 10.1 A. The curves of the data sheet show about 1 % less at 100 C, and at a total supply of 28 V about 3 % more for a device that sources current and slightly less for one that sinks it; the load stands between one of each, and the lower limit holds. Bring-up step 6 measures every device.

**The rail is 28 V although the guide of the design states 25 V at most.** The parts that stand on the rail take it: OPA549 60 V, L7805 and L78L12 35 V, the ceramic and aluminium capacitors 35 V, once C20 and C22 are replaced. The rail is needed: the winding across B0 at 60 C, the tether and the shunt take 15.3 V at 8.1 A, and the two output devices need up to 9.4 V (data sheet, worst case). The edge still meets its limit at 26.5 V and misses it at 26.0 V.

The parts list of the published design leaves out all chip resistors and capacitors. Their values stand in its schematic. Per fitted channel: 10 kohm five times, 2 kohm four times, 1 kohm twice, 3.3 kohm twice, 470 pF twice, 1 nF once, 1 uF twice, 10 uF four times. For the common part take them from page `GPA_dortmund_1`. Seven kinds of place carry no value there (C10, C11, C12, C17, C18, C24 and the one beside each difference amplifier); they are decoupling capacitors, and 100 nF X7R is fitted (a choice of this project).

## What the model gives

Model: ngspice with a card of the OPA549 written from its data sheet. The maker's macromodel, run once in the same circuit, gave 24.6 us to 99 % and a peak of 8.23 A where the card gives 25.2 us and 8.28 A.

| Quantity | Result | Asked |
|---|---|---|
| time from the command to 8 A | 24.5 to 27.5 us | 30 us (REQ-GRD-003) |
| overshoot | 0.4 to 4.2 % | peak below 10 A |
| phase margin, loop with the load | 57 to 63 degrees | 45 degrees (plan) |
| phase margin, mirror amplifier | 81 degrees | 45 degrees (plan) |
| dissipation on the plateau, each output device | 48 to 72 W for 300 us | - |
| current with the command beyond the limit | 9.02 A; 9.92 A with devices 10 % high | 10 A at most (REQ-GRD-004) |
| the edge with devices 10 % low (8.12 A) | 8 A after 27.5 us, plateau 8.10 A | 30 us, 8 A |
| held at the limit, each device | 75 W along B0, 58 W across | the r.m.s. trip of `hw-base-safety` |

A channel held at the limit heats the junction by 105 K above its case, so the thermal shutdown of the device (160 C) is close with a warm sink: that shutdown is not a safety function. The limit on the r.m.s. current is a separate trip.

## Bring-up

Work on the bench, with a dummy load of 1.1 ohm and 10 uH and a laboratory supply limited to 1 A; no head, no person.

1. Assemble the regulators, the reference, the isolator, the DAC and the ADC in the order of the guide of the design (`docs/pages/assembly-instructions.rst`), and test each step as it says, at 15 V.
2. Before fitting the output devices, measure 820 ohm from the lifted pin 8 to pins 5 and 7 of each place. An open pin 8 sets the limit to about 0 A: the channel then gives no current. A pin 8 shorted to the negative supply sets it to 10 A nominal, 11 A with the tolerance, and must not occur; the measurement excludes both.
3. Fit one channel. Command 0 A; the current of the load must be below 50 mA.
4. Raise the rail to 28 V. The case of the 5 V regulator must stay below 80 C.
5. Step to 1 A, then 4 A, then 8 A, 300 us long and 1 % duty at most. Record the current with a probe of its own. Compare the time to 8 A, the overshoot and the ringing with the table. Ringing means less margin than the model has: go back to 1 nF and report it.
6. Measure the limit of every output device, both directions of the current, into 0.5 ohm for 300 us. Put 2.7 kohm (1 %) in place of the 820 ohm of one device at a time (7.36 A nominal) and command full scale, 9.4 A; that device then limits, whatever the other does. The reading over 7.36 A is its factor. Accept 0.92 to 1.10. A device outside gets a resistor of its own, 15800 x 4.75 V x factor / 9.0 A - 7500 ohm, or is replaced. Put the 820 ohm back and command full scale again: at most 9.9 A.
7. Set `gpa_fhdo_current_per_volt = 3.76` in the configuration of the console and run the calibration of the console software.

**The current read-back is wrong below about -5 A**: the difference amplifier cannot reach its negative rail (stated in `TODO.txt` of the design). Calibrate with positive currents and up to -4 A, and never use the read-back for a trip.

## When it is finished

The design files are those of the pinned commit, so their fabrication set is the one published there (`CAMOutputs 1.2`). **A board without a layout is not finished**, and this one has a layout, but nobody of this project has ordered it. The item is finished when a board built with the changes above has passed the seven steps, and bench test T-V8 of the design basis with the head.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../../docs/VERIFICATION.md).
