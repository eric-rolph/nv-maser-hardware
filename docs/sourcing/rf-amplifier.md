# Sourcing: the RF power amplifier

Owner package: `hw-base-unit`. Lines: `bom/base-unit/rf-amplifier.csv`. Requirements REQ-ELE-003, REQ-RFC-008, REQ-RFC-018. Nothing has been ordered and nobody has been asked.

**A part of the 100 W class that covers the band exists: the Tomco BTM00250-AlphaS.** The design basis had found none. Its price, its blanking and its output impedance are not known, so the request is ready but the line stays `unverified`.

## What was found on 2026-12-29

| Part | Band | Power | Blanking | Page | Verdict |
|---|---|---|---|---|---|
| Tomco BTM00250-AlphaS, module | 0.1 to 30 MHz | 250 W pulsed, 20 % duty, 100 ms; 50 W continuous | GATE input, "very low interpulse noise", no figure | maker's page opened | **first choice**; more power than the head may get, so the drive is limited in hardware |
| Tomco BTM00250-AlphaSA, module | 0.5 to 150 MHz | as above | as above | same page | second choice |
| Tomco BT00250-AlphaS, rack unit | 0.1 to 30 MHz | 250 W, 20 % duty | as above | same page | with its own mains supply, whose isolation and converters would have to be judged |
| Electronics & Innovation 2100L, rack unit | 0.01 to 12 MHz | 100 W, class A | none stated | page of a dealer opened: 795 USD used, in stock | bench only: class A noise during reception, no gate, mains supply |
| Mini-Circuits LZY-22+ | 0.1 to 200 MHz | 30 W | digital, 70 dB typical (search result) | maker's page refused to open; 2769.31 USD, 10 at DigiKey (aggregator page) | bring-up part |
| open design of the OSI2 ONE project | 1.8 to 54 MHz | 1 kW peak | - | search result | ten times too much; fallback if nothing can be bought, driven down |

Supply of the Tomco module: 48 V for pulses, 28 V for continuous use, 3.3 to 8 A; GATE input of 1 kohm; 7.9 x 4.7 x 1.5 in. These four come from search results on its manual and a dealer page: UNVERIFIED.

## What decides

1. The impedance of the output during the pulse and for 30 us after it, gated and not driven. The damping of the head rests on it, and no maker states it.
2. The noise at the output while blanked.
3. The converters inside, if any, and their frequencies.

The request: [request_rf-amplifier.md](request_rf-amplifier.md).
