# Console: wiring and software

Owner package: `hw-base-unit`. Interfaces IF-04 and IF-05 of [interfaces.yaml](interfaces.yaml); requirements REQ-RCV-008, REQ-RCV-009, REQ-SAF-008. Nothing has been built.

The console is a Red Pitaya SDRlab 122-16 (order number IZD0021) under MaRCoS. It samples the echo directly at the Larmor frequency; there is no frequency conversion in analogue hardware. The software is pinned by commit in [third_party/README.md](../../third_party/README.md) and not copied.

## Connections

| Port of the board | Goes to | Conductor | Carries |
|---|---|---|---|
| IN1 | output of the gain block (`pcb/base-gain`) | `coax` receive, after the gain block | the echo: `rx0` of MaRCoS |
| IN2 | output of the reference channel on the same board | `coax` reference | the interference reference: `rx1` of MaRCoS |
| OUT1 | drive limiter of the trip board (`pcb/base-safety`), then the RF module | `coax` transmit, before the amplifier | the transmit pulse: `tx0` |
| OUT2 | not connected, closed with 50 ohm | - | - |
| transmit gate (`tx_gate`) | trip board, which passes it to the GATE input of the RF module | internal | the amplifier is on only while the gate is on |
| receive gate (`rx_gate`) | trip board, then core `C1` of the tether (damping control) | `cores` | start of the damping after the pulse |
| trigger (`trig_out`) | port in the rear panel | IF-06 | research path only |
| extension connector, control bus | GPA-RP-Adapter, then a network cable to the gradient amplifier | internal | set points and read-back of the gradient amplifier; isolated on the amplifier board |
| supply | supply B5G210 | internal, twisted pair | 5 V |
| network | inner side of the network isolator | `console-link` | commands and data |

Which pin of the extension connector carries which gate is fixed by the logic image; read it from the pinned image and its documentation at bring-up. It could not be read here: UNVERIFIED.

**Two receive inputs, and what the second one carries.** The interference study of the twin (S07) needs two references, a coil and a skin electrode, on one input. The design basis asks for two digitised channels: signal and reference. The table of reference channels of the twin did not exist when this page was written. The decision here: the reference line of the tether carries the reference coil, which alone sees the magnetic share of the interference and decides REQ-EMI-001 in that study. The skin electrode is the ground contact of the head; it is not digitised in the first build. A second digitised reference needs a second console on the same clock, because this board has no third input. The combiner of both references on one line is left to `hw-base-safety` and `hw-head-electronics`.

## Clock

The converters run at 122.88 MHz from the oscillator of the board. Gradient, transmit and receive timing count the same clock, one step is 8.1 ns, so transmit and receive stay coherent without an external reference. The version of the board with an external clock (IZD0032) is needed only for the research path (IF-06) or for a second console.

## What the software can play

Read in the pinned source, `experiment.py`; not run.

| Asked by the head | Possible | How |
|---|---|---|
| one frequency per depth station | yes | `lo_freq`, set per experiment |
| a phase-reversed segment of about 3 us right after each pulse, at half amplitude | yes | `tx0` takes a list of times and complex amplitudes: a step to minus one half, then to zero. The transmit gate stays on through it |
| a stated impedance for some 30 us after the pulse | yes | the transmit gate ends that much later than the drive; the amplifier has to stay matched while it is gated and not driven |
| drive that starts at a zero crossing of the carrier | yes, with a calculation | the oscillator runs freely, so the phase of the complex amplitude is set to the phase the oscillator will have; one step of the clock is 8.5 degrees at the highest station. The same phase is added to the receiver |
| two receive inputs at once | yes | `rx0_en` and `rx1_en` |
| limit of the gradient current | no | the limit is hardware: [pcb/gradient-amp](../../pcb/gradient-amp/README.md) and the trips |

Settings of `local_config.py`: `fpga_clk_freq_MHz = 122.88`, `grad_board = "gpa-fhdo"`, `gpa_fhdo_current_per_volt = 3.76`.

## The isolated link

The network cable of the console ends inside the enclosure on a MED MI 1005. The computer plugs into the outer jack of the isolator through the opening in the rear panel. The isolator has no supply. Its shop page states a test voltage of 5 kV alternating for 60 s and compliance with the 4 kV of IEC 60601-1. **It is the only connection between the base unit and a computer.** Never connect the USB console port of the board while the head is in use, and never connect the network cable of the console without the isolator. The shield of the outer cable must not touch the panel or the deck: use unshielded cable outside.

## The converters on the board

The console board makes its internal voltages with switching converters. The maker publishes no frequency for them. A user who searched for spurs with a near-field probe found about 200 kHz, moving with the input voltage (issue 1059 of `pavel-demin/red-pitaya-notes`, 2022). A comb of 200 kHz has a line inside the keep-out of every station, and the console cannot be blanked while it receives. **REQ-EMI-005 is not met by the console**; change request `CR-hw-base-unit-01` proposes to replace the frequency rule for it by a measured limit. What the design does about it: the board sits in a closed die-cast box, its supply enters through a ferrite core on the box, and both inputs come from a stage with gain, so a line on the board counts less.

Measure at bring-up, before the head is connected: both inputs closed with 50 ohm, the spectrum from 2 to 3 MHz at every station, with the supply at 4.8, 5.0 and 5.2 V. A line inside the slice bandwidth of a station that stands above the noise is moved out by the supply voltage or reported.

## If the board cannot be bought

See [docs/sourcing/console.md](../sourcing/console.md).
