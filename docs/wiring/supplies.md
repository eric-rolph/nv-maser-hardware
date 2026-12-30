# Supplies, isolation and earth

Owner package: `hw-base-unit`. Requirements REQ-SAF-008, REQ-SAF-007, REQ-SYS-006, REQ-EMI-005. Budgets: `cad/base-unit/budget.json`. Nothing has been built; **no claim here replaces the certificates of the parts and the measurement of bench test T-V13**.

## The chain

```
mains -> inlet with two-pole switch and two fuses -> inrush limiter -> isolating transformer 250 VA
      -> isolated 120 V (floating) -> four linear supplies -> rails -> signal ground (the deck, floating)
```

| Step | Part | Notes |
|---|---|---|
| inlet | Schurter KM00.1105.11, two fuses 2 A time lag | suitable for IEC 60601-1 by its data sheet; no line filter, because the capacitors of a filter add leakage current |
| inrush | Ametherm SL2210008, 10 ohm, in the line | the first half wave at 120 V is held below 17 A |
| transformer | Triad VPM240-1040, 250 VA | primary windings for the local mains (100, 120, 220 or 240 V) by the diagram of the maker; the two secondary windings in parallel: 120 V. Dielectric test 4 kV for 60 s, listed to UL 60601-1 |
| 28 V, 1.1 A | Acopian B28G110 | gradient amplifier; 10 mF beside the board |
| 48 V, 0.6 A | Acopian B48GT60 | RF module; 10 mF beside the module |
| 5 V, 2.1 A | Acopian B5G210 | console only |
| +5 V and -5 V, 0.5 A | Acopian DB5-50 | head, gain block, trip board, lamps. Room for `hw-base-safety`: 0.3 A on each rail |

All four supplies are linear and take 105 to 125 V. **There is no switching converter in the supply chain and none on the rails of the head.** For 230 V mains only the wiring of the primary changes; the secondary side stays at 120 V. Each supply has its own fuse at its terminal strip.

## Two means of patient protection, by path

| Path | First means | Second means | State |
|---|---|---|---|
| mains to the conductors and the braid of the head | reinforced insulation of the transformer VPM240-1040 between primary and secondary, tested at 4 kV | in the same insulation: the maker lists the series to UL 60601-1. The number of means of protection is not on the data sheet that was read; ask the maker for the certificate before anybody touches the head | two means by one certified part, certificate open |
| the same path, in reserve | insulation of each Acopian supply between its input and output | - | not counted: the maker states no rating to IEC 60601-1 |
| computer to the console | MED MI 1005, tested at 5 kV | in the same part: 2 MOPP by the data sheet of the maker as a search result quotes it; the shop page states the 4 kV of IEC 60601-1 | two means by one certified part |
| mains to the enclosure, which a hand touches | basic insulation of inlet, transformer and wiring | protective earth of the enclosure | class I |
| head to earth, if somebody else brings mains to the person | the deck and everything on it float: 70 mm to the earthed plate, 7.6 mm to the walls, 5 mm of air at the tether hole | - | one means, as a type F applied part asks; the exact clause was not opened: UNVERIFIED |
| port of IF-06 to the maser module | the ports are closed with plugs while a person is in contact with the head | - | procedure, not insulation |

The digital isolator on the gradient amplifier keeps currents out of the console ground. It is functional and is not counted.

## Earth and signal ground

- **Protective earth**: inlet, one stud in the rear panel, from there one lead each to the mounting plate, the bottom cover, the front panel and the lead of the transformer screen if the part has one. The cases of the four supplies are earthed at their terminals. Under 0.1 ohm from the pin of the inlet to every one of these (engineering value; the clause of IEC 60601-1 was not opened).
- **Signal ground**: the deck. The commons of the supplies, the case of the RF module, the console box, the shields of the coaxial lines and the braid meet there and nowhere else.
- **They are not joined.** The interference study of the twin (S07) finds that earthing the base unit costs 10 dB of rejection, and that 1 nF across the isolation already triples the current through the ground contact. Measure the capacitance between deck and earthed plate with everything fitted: 1 nF at most. The air gaps give some 30 pF (estimate); the supplies are the unknown part.

At 120 V and 60 Hz, 1 nF passes 45 uA; the limit in normal condition is 100 uA.

## Power

| | Low | Nominal | High | Limit |
|---|---:|---:|---:|---:|
| average from the mains, W | 27 | 46 | 111 | 50 |
| largest from the mains, every supply at its rated current, VA | - | 219 | - | 600 |

The nominal average meets REQ-SYS-006; the high value, with the console at the 2 A of its data sheet, the gradients at their r.m.s. limit and the RF at the duty asked for, does not. Linear supplies turn more than half of what they take into heat. Change request `CR-hw-base-unit-02` asks for a higher limit of the average and a definition of the peak.

**The pulses do not reach the mains.** Both gradient channels at the operating current draw 454 W from their rail, the RF module 244 W from its own, together 698 W. The capacitors give it: the gradient rail sags by 0.7 V during the edge and 1.2 V over the pulse, the RF rail by 0.2 V. The supplies refill them within their own current limit. So the limit of 600 W holds at the mains even when the pulses coincide, which the budget study S25 (634 W on a 20 V rail) did not assume.

The capacitors hold 15 J after switching off. The rails are below 60 V. Wait 30 s, then check with a meter before working on them.

## First power

1. Without the four supplies connected: measure the insulation between mains and secondary, and between secondary and earth (500 V, above 10 Mohm).
2. Transformer alone: the secondary is 120 V within 10 % without load and floats.
3. One supply after the other, each with a resistor for a load; then the capacitors. The electronic limit of a supply charges 10 mF in less than a second; if a supply stays in its limit, disconnect the capacitor and report it.
4. Deck to earth: above 10 Mohm, 1 nF at most.
5. Leakage current of the braid to earth and to the mains by the procedure of T-V13. Only then the head.
