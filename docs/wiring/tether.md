# Tether: conductors, connectors, mass

Owner package: `hw-base-unit`. Interface IF-04 of [interfaces.yaml](interfaces.yaml); requirements REQ-SYS-005, REQ-SYS-004, REQ-SAF-017. Nothing has been built or weighed.

The tether is 2.0 m long between the head and the front panel, fixed to the head, with 0.5 m more behind the panel. Parts: `bom/base-unit/tether.csv`.

## Conductors

`Name` is the label on both ends. The conductor column names the entry of IF-04.

| Name | Conductor | From, base unit | To, head | Carries |
|---|---|---|---|---|
| X1 | `coax` | output of the RF module, through the trip board | transmit branch of the front-end board | transmit pulse |
| X2 | `coax` | input of the gain block | output of the preamplifier | echo |
| X3 | `coax` | input of the reference channel | reference coil and its buffer | interference reference |
| G1, G2 | `gradient-pairs`, pair one | gradient amplifier X9, contacts 1+2 and 3+4 | gradient board, winding along B0 | gradient along B0 |
| G3, G4 | `gradient-pairs`, pair two | gradient amplifier X7, contacts 1+2 and 3+4 | gradient board, winding across B0 | gradient across B0 |
| C1 | `cores` | trip board | front-end board | damping control |
| C2 | `cores` | trip board | front-end board | bias of the transmit and receive switch (spare if the switch stays passive) |
| C3 | `cores` | trip board | front-end board | return of C1, C2 and C8 |
| C4, C5 | `cores`, twisted | trip board | sensor in the wire plane of the coil | temperature of the former |
| C6, C7 | `cores`, twisted | trip board | sensor on the magnet | temperature of the magnet |
| C8 | `cores` | trip board | resistor to C3 on the capacitor card | identification of the fitted card |
| C9, C10 | `cores`, twisted | trip board | joined in the head | trip loop: opens when the tether is broken or unplugged |
| P1, P2 | `analogue-supply` | supply DB5-50, + and - | front-end board | positive and negative rail |
| P3 | `analogue-supply` | supply DB5-50, common | front-end board | common of the rails |
| B | braid over all | deck, one strap behind the clamp | the one ground point of the head | screen; never joined to the earthed panel |

Contacts of the plugs X9 and X7 are those of the published schematic (P1 and P2 one end, P3 and P4 the other). The pinout of the 16-contact plug: C1 to C10 on 1 to 10, P1 on 11, P2 on 12, P3 on 13 and 14, 15 and 16 free. The trip board of `hw-base-safety` carries its socket.

## Connectors

| End | Conductor | Connector |
|---|---|---|
| base unit, inside | X1, X2, X3 | SMA plug for RG400, Amphenol RF 132195 |
| base unit, inside | G1 to G4 | Molex Mini-Fit Jr plug 39-01-2040 with contacts 39-00-0047, two |
| base unit, inside | C1 to C10, P1 to P3 | one plug of 16 contacts, 3 mm pitch, chosen with the trip board |
| head | all | none: the tether is fixed to the head and soldered behind its strain relief. A connector would add up to 60 g (S25 of the twin) and a magnetic part beside the plate |

**Nothing in the head end is ferromagnetic**: RG400 has a centre conductor of silver-plated copper, the wires are silver-plated copper, the braid is tinned copper. RG316 is not used. Test every lot with a magnet. **No ferrite and no choke** sits closer than 0.3 m to the head; the design has none on the tether at all, and one core on the supply of the console inside the base unit.

## Order of the conductors

Three coaxial lines in the middle as a triangle, the two gradient pairs and the thirteen cores in its grooves, a wrap of PTFE tape, the braid, the jacket. Diameter about 16 mm over the jacket (estimate). The pairs are twisted at 25 mm or less.

## Mass

| Part | kg/m | Source |
|---|---:|---|
| 3 x RG400 | 0.192 | maker's data sheet, 64 g/m |
| 4 x AWG 18 | 0.049 | M22759/11-18, 8 lb per 1000 ft |
| 13 x AWG 26 | 0.037 | M22759/11-26, 1.9 lb per 1000 ft at most |
| braid | 0.052 | Techflex MBN0.50SV, 3.5 lb per 100 ft |
| jacket | 0.043 | estimate |
| **sum** | **0.373** | `cad/base-unit/budget.json` |

The limit of the re-issued design basis is 0.38 kg/m, met with 2 % to spare, which is less than the uncertainty of the jacket. The first issue, still vendored here, says 0.30 kg/m; the coaxial lines alone take 0.19 of it, and that limit cannot be met with the conductors that the same requirement lists. Weigh one metre before the tether is closed.

## Strain relief

At the base unit the jacket is held by two plastic halves over 30 mm behind the front panel (`cad/base-unit/tether_clamp_base`, `tether_clamp_cap`). The bore is 0.5 mm smaller than the jacket and the halves close on a gap of 1.5 mm. A pull of 60 N needs a grip of 100 N on each half at a friction of 0.3 (estimate); the two M4 screws give that many times over. Tighten until the gap is even, not to the stop. The conductors behind the clamp have 0.1 m of slack, so no joint sees the pull. The pull test of REQ-SAF-017 (60 N, 1 min, 2 mm) is a bench test.

The jacket passes the earthed panel in a hole of 26 mm with 5 mm of air all round, because the braid belongs to the floating side.
