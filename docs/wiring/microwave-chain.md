# Microwave chain of the maser module, with ports P1 and P2

Owner package: `hw-maser-detect`. Serves REQ-MSR-006, REQ-MSR-007, REQ-MSR-008 and REQ-ELE-005; interfaces IF-06 and IF-11. Nothing here has been built or measured. Levels: `cad/maser-detect/analysis/level_plan.py`; part data and their evidence: `cad/maser-detect/detect_params.py`.

The chain is a research path. It is not in the imaging path, and the comparison it allows (T-M12) is expected to go against the maser: it loses 12.2 dB ahead of the maser, which no amplifier behind it can bring back.

```
P1 ── K1 ── LPF ── pad ── bias tee ── U1 ──►── DC1 ── K2 ──┬── circulator 1►2 ── P2 ── coupling loop
(Larmor)    5 MHz                     ▲ LO     ▲ drive     │         3
                                      │        │           └── bypass   │
             SynthHD A ── 3 dB ── splitter     SynthHD B                ▼
             9.8 GHz - f_L            │        9.800 GHz     K2 ── X-band LNA
                                      ▼ LO                              │
   second digitiser ◄── LPF ── ZFL-500LN+ ◄───────────────── U2 ◄───────┘
```

## Ports and relays

| | Impedance | Frequency | Is |
|---|---|---|---|
| P1 | 50 ohm | Larmor frequency, 2.19 to 2.94 MHz | input for the bench probe only, through relay K1 (IF-06) |
| P2 | 50 ohm | 9.800 GHz | port 2 of the circulator, where the cable of the coupling loop is screwed on (IF-11) |

- **K1, transfer relay at P1.** De-energised: probe to its own 50 ohm amplifier and first digitiser. Energised: probe to this chain. Asked: 0.1 dB, 60 dB of isolation. The MTS-18XL-B+ is listed with 0.1 dB at its low end and 76 to 100 dB (search summary of the data sheet: UNVERIFIED, measure both).
- **K2, transfer relay at the X band.** De-energised: the signal passes the circulator and the maser. Energised: it goes from the coupler straight to the low-noise amplifier. Gain, noise and compression of the maser are the difference.
- Both relays take 24 V. They switch in the pauses of a sequence, never under power.

For the Y-factor the noise source replaces the cable from DC1 at K2. Both sidebands then reach U2: the maser amplifies one, the amplifier hears both, so subtract the noise of the unwanted one.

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
| DC1, K2, circulator: **P2** | **-103.0** | **-102.2** |
| coupling loop | -103.7 | -102.9 |
| maser, 20 dB | -83.7 | -82.9 |
| X-band amplifier | -65.0 | -64.2 |
| U2, ZFL-500LN+, low-pass: digitiser | -48.1 | -47.3 |

The input lies 11.5 and 18.5 dB below the echo at P1 (10 dB asked, REQ-MSR-008) and 7.6 dB or more below the level at which the maser compresses, -94.6 dBm. Echo and compression level are models of the twin for its first chain; the study of the maser dynamics (S19) has not replaced them. Behind the maser the chain adds 495 K, which is 5 K at P2 for 20 dB of gain.

## The leak of the oscillator

A mixer lets part of its oscillator through: +10 dBm less 36 dB of isolation arrive at the maser as -28 dBm, only one Larmor frequency beside the line. An upper estimate says that this takes 23 to 46 % of the inversion. **So the carrier is nulled**: the bias tee ahead of U1 adds a small direct current to the signal port, set for the least carrier at P2 on a spectrum analyser. 19 dB of null bring the loss to 1 %. Do this before every measurement of gain or noise, and repeat it when the frequency changes.

The other sideband lies twice the Larmor frequency below the line, outside the gain of the maser. It is as strong as the signal and does no harm.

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
