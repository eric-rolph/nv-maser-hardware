# Detection of the spin line: optics, detector, channel to the controller

Owner package: `hw-maser-detect`. Serves REQ-LCK-003 (lock), REQ-SHM-004 (line width), REQ-LAS-001 (joints). Nothing here has been built or measured; every performance number is a prediction of `cad/maser-detect/analysis/detection_budget.py` (results file beside it).

## What was chosen

**The spin line is read optically**: the red light of the diamond, taken from the free end of one beam tube, falls when the microwave drive meets the line. Reasons:

- The signal does not depend on the frequency of the resonator. A reflected microwave tone is quieter on paper (0.6 nT/rtHz against 0.10 uT/rtHz) but reads a warm resonator as a change of the field, and exists only where the maser amplifies.
- It works before the maser does: at first light, at alignment and for the shim cycle.
- One bought detector, one lens, one filter and one turned part do it.

The twin's lock study (S18), which is to make this choice, had not been run. The microwave reading needs no further part: the drive enters through the coupler of the [microwave chain](microwave-chain.md) and the second digitiser hears the answer. If S18 prefers it, the collector is left off and a black cap closes the port.

## Light path

| Order | Part | Note |
|---|---|---|
| 1 | diamond, rod, hole of the end plate, bore of the heat stem | drawn by `hw-maser-module` |
| 2 | dichroic of the beam tube | reflects the green pump into the axis, passes the red light straight on |
| 3 | `collector-body`, spigot 12 mm deep in the port of 30 H8 | overlap above the 10 mm of REQ-LAS-001; four M4 screws |
| 4 | lens AC254-030-B on its shoulder, ring SM1RR | flat side to the detector; about 100 mm from the diamond |
| 5 | filter FELH0650, ring SM1RR | arrow away from the lens; stops the green light and most of the light of the neutral centres |
| 6 | detector PDA100A2 on the thread, locked with a ring SM1RR | the housing closes the body: no straight path leads out (tests/maser_detect) |

All surfaces of the body are black. The tube must take 0.15 W of red light and 0.12 W of green (REQ-PMP-007); the collector takes less than 1 mW of it, so **the absorber of that requirement stays in the tube of `hw-maser-module`, as a ring around the clear aperture of 23 mm**.

## Budget

| | Predicted | Asked |
|---|---|---|
| Light on the detector | 159 uW (80 to 320 uW for half and twice the collection) | 10 uW, on which the noise estimate of the twin's magnet memo rests |
| Output at the 20 dB setting | 1.0 V (0.5 to 2.0 V) | below 10 V |
| Noise of the discriminator | 0.10 uT/rtHz | 0.4 uT/rtHz or less, REQ-LCK-003 |
| Width of the line, one spectrum of 15 s | 0.7 % error | 5 % change resolved, REQ-SHM-004: it is 5.0 times the error of a difference |
| Time of a shim cycle of 48 spectra | 12 min | - |

**The noise of the pump laser decides, not the light.** Shot noise alone would give 2.3 nT/rtHz. The budget assumes a relative laser noise of 3e-6 per rtHz at 1 kHz (-110 dB/Hz, an estimate; the maker states nothing) and has room up to 1.2e-5 per rtHz (-98 dB/Hz). Measure it with this detector on the first laser head, before the second is ordered. If it is worse, a second detector on the pump light, subtracted in the controller, is the remedy.

Weakest inputs: contrast 1 % for one crystal direction, shared by three equal hyperfine lines (literature, 1 to 3 %, read as a search summary: UNVERIFIED), and the collection.

## Connections

| From | To | Cable | Signal |
|---|---|---|---|
| PDA100A2 output (BNC) | controller, lock input | BNC, 1 m, through the cable labyrinth of the enclosure | 0 to 10 V from 50 ohm, 1.0 V expected, content to 3 kHz |
| PDA100A2 supply | supply of the maker, outside the enclosure | supplied | +-12 V |
| controller, modulation output | synthesiser, external modulation input | coaxial | sine at 1 kHz |
| controller, gate output | synthesiser, trigger input | coaxial | drive off during echoes of a maser experiment |
| synthesiser channel B | coupler DC1, coupled port, through 20 dB | hand-formable, SMA | 9.800 GHz |

**To be built into the driver board (`hw-maser-driver`), because the protocol file of the controller did not exist when this was written:**

- The lock input has 10 kohm or more and **survives 10 V**. A divider of 1 to 3.3 brings 10 V to the 3.0 V of the converter; a clamp follows it.
- It is sampled at 40 kHz or faster, in step with the modulation, and demodulated in firmware: five whole periods of 1 kHz per value, 200 values a second (`lock_update_rate_min_Hz`).
- The modulation output gives a sine with an amplitude that sets +-0.40 MHz at the source. The input range of the source was not read: UNVERIFIED.

## Setting up

1. Laser off, tube closed. Turn the gain switch to 0 dB, then switch the detector on.
2. Service filter in, beam on: the output rises. Slide the lens between its rings for the largest signal, then lock the rings.
3. Full pump: choose the gain for 0.5 to 2 V.
4. Drive at -47 dBm at port P2 (about -5 dBm at the source, ahead of the 20 dB attenuator and the 20 dB coupler). Sweep the lock coil and find the line; the first harmonic crosses zero at its centre. More drive makes the line wider, not better.
5. For the line width use half the drive, switched on and off at 300 Hz, 61 points over 9 MHz.

**While the maser amplifies echoes the drive must be off**: it saturates the same line. Lock in the gaps of the sequence and hold the current during an echo train.
