# Microwave chain of the maser module, with ports P1 and P2

Owner package: `hw-maser-detect`. Serves REQ-MSR-006, REQ-MSR-007, REQ-MSR-008 and REQ-ELE-005; interfaces IF-06 and IF-11. Nothing here has been built or measured. Levels: `cad/maser-detect/analysis/level_plan.py`; part data and their evidence: `cad/maser-detect/detect_params.py`.

The chain is a research path. It is not in the imaging path, and the comparison it allows (T-M12) is expected to go against the maser: it loses 12.7 dB ahead of the maser, which no amplifier behind it can bring back.

```
P1 ── K1 ── LPF ── pad ── bias tee ── U1 ──►── DC1 ── IS1 ── K2 ──┬── circulator 1►2 ── P2 ── coupling loop
(Larmor)    5 MHz                     ▲ LO     ▲ drive            │         3
                                      │        │                  └── bypass   │
             SynthHD A ── 3 dB ── splitter     SynthHD B                       ▼
             9.8 GHz - f_L            │        9.800 GHz     K2 ── IS2 ── X-band LNA
                                      ▼ LO                                     │
   second digitiser ◄── LPF ── ZFL-500LN+ ◄───────────────── U2 ◄──────────────┘
```

## Ports and relays

| | Impedance | Frequency | Is |
|---|---|---|---|
| P1 | 50 ohm | Larmor frequency, 2.19 to 2.94 MHz | input for the bench probe only, through relay K1 (IF-06) |
| P2 | 50 ohm | 9.800 GHz | port 2 of the circulator, where the cable of the coupling loop is screwed on (IF-11) |

- **K1, transfer relay at P1.** De-energised: probe to its own 50 ohm amplifier and first digitiser. Energised: probe to this chain. Asked: 0.1 dB, 60 dB of isolation. The MTS-18XL-B+ is listed with 0.1 dB at its low end and 76 to 100 dB (search summary of the data sheet: UNVERIFIED, measure both).
- **K2, transfer relay at the X band.** De-energised: the signal passes the circulator and the maser. Energised: it goes from the coupler straight to the low-noise amplifier. Gain, noise and compression of the maser are the difference.
- Both relays take 24 V. They switch in the pauses of a sequence, never under power.

For the Y-factor the noise source replaces the cable from IS1 at K2. Both sidebands then reach U2: the maser amplifies one, the amplifier hears both, so subtract the noise of the unwanted one.

## One oscillator, on the console clock

- Channel A of the synthesiser gives 9.800 GHz less the Larmor frequency (9.7971 to 9.7978 GHz). The splitter sends it to U1 and U2, so its phase cancels between up- and down-conversion.
- Source +16.9 dBm; splitter 3.9 dB; pad 3 dB; **+10 dBm at each mixer**. The source gives up to +20 dBm.
- Channel B gives the drive of the spin line and the test tone, from the same reference.
- **Reference.** The source takes 10 to 100 MHz. The console runs at 122.88 MHz, so its clock cannot be used as it is. Its second transmit output, set to a steady 20 MHz, is derived from that clock and serves as the reference (conductor `clock-and-timing` of IF-06).
- **Second digitiser.** It runs on its own clock; its second input records the same 20 MHz, and the software takes the difference of the two clocks out of the data. A digitiser version for an external clock exists and makes this unnecessary; it was out of stock.

## Level plan

Peak level of the echo of the imaging protocol, in dBm:

| After | 10 mm station, pad 3 dB | 5 mm station, pad 10 dB |
|---|---:|---:|
| P1 | -91.5 | -83.7 |
| K1, low-pass, pad | -95.1 | -94.3 |
| U1, one sideband | -101.7 | -100.9 |
| DC1, IS1, K2, circulator: **P2** | **-103.5** | **-102.7** |
| coupling loop | -104.2 | -103.4 |
| maser, 20 dB | -84.2 | -83.4 |
| X-band amplifier | -66.0 | -65.2 |
| U2, ZFL-500LN+, low-pass: digitiser | -49.1 | -48.3 |

The input lies 11.9 and 18.9 dB below the echo at P1 (10 dB asked, REQ-MSR-008) and 8.0 dB or more below the level at which the maser compresses, -94.6 dBm. Echo and compression level are models of the twin for its first chain; the study of the maser dynamics (S19) has not replaced them.

**Noise behind the maser.** U2 has no image filter: noise from twice the Larmor frequency below the line, which the X-band amplifier amplifies and the maser does not, falls on the signal. The chain adds 591 K counted in the band of the signal alone and 1447 K with the image (300 K taken at its input). For 20 dB of gain that is 6 K and **14 K** at the maser: the second number is the one that counts, small against the 75 K the basis expects of the maser itself. With the maser bypassed the image doubles the noise. A filter cannot cut a band only 4.4 to 5.9 MHz away at 9.8 GHz; an image-reject mixer could, and is not needed for the tests.

## Reflections: the maser hears its own output

The maser is a reflection amplifier: what it sends out and the chain sends back is amplified again. Loop gain is its 20 dB less the losses and the return losses on the way. No page gives the match of the modules at 9.8 GHz; 10 dB for mixer and amplifier is an estimate, and so is VSWR 1.25 for the circulator. Worst phases:

| Way round | Without isolators | As drawn |
|---|---:|---:|
| circulator 2 to 3, X-band amplifier, 3 to 1, up-converter, 1 to 2 | -3.6 dB | -17.6 dB |
| circulator 2 to 1 against its isolation, up-converter, 1 to 2 | -12.3 dB | -19.3 dB |
| both together | -0.9 dB: next to oscillation | -12.4 dB: gain within 2.4 dB |

**This is why IS1 and IS2 are there.** They stand on both sides of K2, so the way with and the way without the maser carry the same loss.

The match of port 2 itself (-0.5 dB for the loop) lies ahead of any isolator. Its phase hardly changes across a line of 75 kHz, so it acts like another coupling: the external Q that gives 20 dB lies between 3,450 and 5,550 instead of at 4,375, inside the range of the coupling loop, and the resonator is pulled by up to 0.27 MHz. Therefore:

- set the coupling and the tuning **with the whole chain connected**, coming from the side of low gain, never against an ideal termination;
- screw the cable at P2 down and do not touch it afterwards: one degree of phase changes the gain by up to 0.2 dB;
- measure the return loss of every module at 9.8 GHz before the first use: 10 dB or better at mixer and amplifier. S19 has to include these reflections; here they are an estimate.

## The leak of the oscillator

A mixer lets part of its oscillator through: +10 dBm less 36 dB of isolation arrive at the maser as -28 dBm, only one Larmor frequency beside the line. An upper estimate says that this takes 21 to 43 % of the inversion. **So the carrier is nulled**: the bias tee ahead of U1 adds a small direct current to the signal port, set for the least carrier at P2 on a spectrum analyser. 19 dB of null bring the loss to 1 %. Do this before every measurement of gain or noise, and repeat it when the frequency changes.

The other sideband lies twice the Larmor frequency below the line, outside the gain of the maser. It is as strong as the signal ahead of the maser, and U2 folds it back onto the signal with the phase of the path:

- with the maser in the path it lies 20 dB below the signal and changes it by up to 0.9 dB;
- **with the maser bypassed both sidebands are equal and can cancel.** Measure gain and compression with the single tone of channel B, never by comparing up-converted echoes with and without the maser.

## Connections

| From | To | Cable |
|---|---|---|
| base unit, bench port | K1 | coaxial 50 ohm, SMA at K1 (IF-06, `bench-port`) |
| base unit, second transmit output, 20 MHz | synthesiser reference input; second digitiser, input 2 | coaxial with a tee at the synthesiser |
| base unit, trigger and blanking | synthesiser trigger; K1 and K2 driver | coaxial |
| all paths at 9.8 GHz | - | hand-formable 0.086 inch, SMA, 0.3 m or shorter |
| circulator port 2 | coupling cable of the resonator | SMA; non-magnetic within the stray field |

Put the circulator, which holds a magnet, and the relays **outside the field of the maser magnet**: 0.25 m or more from its centre (estimate). The other direction, their stray field at the diamond, is constant and is taken up by trim and shim as long as they do not move: screw them down.

Supplies: 5 V for the X-band amplifier, 15 V for ZFL-500LN+, 24 V for the relays, all linear, none shared with the base unit (IF-06).
