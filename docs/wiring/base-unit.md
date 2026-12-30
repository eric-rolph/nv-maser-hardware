# Base unit: wiring

Owner package: `hw-base-unit`. Interfaces IF-04 and IF-05 of [interfaces.yaml](interfaces.yaml). Detail pages: [console.md](console.md), [supplies.md](supplies.md), [tether.md](tether.md). Arrangement: `cad/assemblies/base_unit`. Nothing has been built.

```
 REAR PANEL                                                                 FRONT PANEL
 mains -> inlet -> NTC -> transformer -> bucking transformer -> 118 V floating
                                     |-> B28G110 28 V --+-- 10 mF -> gradient amplifier ==G1..G4==> tether
                                     |-> B48GT60 48 V --+-- 10 mF -> [relay of the trip board] -> RF module
                                     |-> B5G210   5 V ----------> console
                                     '-> DB5-50 +-5 V ----------> trip board, gain block ==P1..P3==> tether
 computer <-> MED MI 1005 <-> console
              console OUT1 -> drive limiter (trip board) -> RF module -> power sensor (trip board) ==X1==> tether
              console tx_gate -> trip board -> GATE of the RF module
              console IN1 <- gain block <==X2== tether      console IN2 <- reference channel <==X3== tether
              console control bus -> GPA-RP-Adapter -> network cable -> gradient amplifier
              trip board ==C1..C10== tether; stop button, reset button, lamps
```

## Wire list

| No. | From | To | Wire | Remarks |
|---|---|---|---|---|
| 1 | inlet L, N | limiter, then transformer primary | AWG 18, 600 V | through both fuses and both poles of the switch |
| 2 | inlet PE | stud in the rear panel | AWG 16, green and yellow | ring lug, bare metal under it; then to plate, covers, front panel |
| 3 | transformer secondary | bucking transformer, then the four supplies | AWG 18, twisted, 600 V | [supplies.md](supplies.md), "Voltage of the isolated bus"; star behind the bucking transformer; along the rear and the left side of the plate, away from the deck |
| 4 | B28G110 | capacitor, then X2 of the gradient amplifier | AWG 16, twisted | all contacts of each pole of X2 in parallel |
| 5 | B48GT60 | capacitor, then relay of the trip board, then RF module | AWG 16, twisted | the relay stands behind the capacitor, so a trip leaves no energy at the module |
| 6 | B5G210 | console | AWG 20, twisted | one ferrite core at the console box, two turns |
| 7 | DB5-50 | trip board | AWG 22, three wires twisted | the trip board fuses P1 and P2 to the head |
| 8 | OUT1 | trip board, RF module input | coaxial, 50 ohm | |
| 9 | RF module output | trip board, then X1 | RG400 | |
| 10 | gain block outputs | IN1, IN2 | coaxial, 50 ohm | |
| 11 | adapter on the console | X4 of the gradient amplifier | network cable, 0.3 m, unshielded | |
| 12 | common of every supply | deck, one screw | AWG 14 | the only place where the commons meet |
| 13 | deck | nothing else | - | no lead to protective earth |

## What a trip does

The trips are hardware on the board of `hw-base-safety` (`pcb/base-safety`, REQ-ELE-006). This package gives it the places and the wires: the relay in the 48 V lead, the gate line, the drive line, the 28 V lead (wire 4 passes its connector if that package breaks it there), the stop button in the trip loop, and the socket of the tether. **Without that board the base unit must not drive a head**: the r.m.s. limit of the gradient current, the limit of the average RF power and the limit for a stuck transmitter live there.

## RF amplifier

The RF module is asked for by [docs/sourcing/request_rf-amplifier.md](../sourcing/request_rf-amplifier.md). Its place, supply and gate are ready for the Tomco BTM00250-AlphaS. **Its 250 W are more than the head may get**: the drive limiter of the trip board holds the peak power at the coil to 125 W at most, and a fixed attenuator in the drive line, chosen when the gain of the module is measured, makes full scale of the console 120 W.

For bring-up on phantoms the Mini-Circuits LZY-22+ (30 W) may take its place, outside the enclosure:

| Terminal | Goes to |
|---|---|
| RF in | console OUT1 through an attenuator: 43 dB of gain, so 30 W needs 2 dBm |
| RF out | X1 of the tether through the power sensor |
| supply | laboratory supply 24 V, 6 A, floating; about 5.5 A flow whether it sends or not (search result, data sheet not opened) |
| blanking input | the gate line of the trip board; the level and the polarity are read from the data sheet first: UNVERIFIED |
| cooling | the version with heat sink and fan (LZY-22X+), or a plate that keeps the case at its limit |

It takes about 130 W all the time, so it is not part of the power budget of the base unit, and it is never used with a person.

## Order of service

Switch off, pull the mains plug, wait 30 s, measure both capacitors. Top cover (screws of the enclosure). Unplug the network cable of the gradient amplifier, the plugs X2, X7 and X9, the SMA plugs and the 16-contact plug; the deck then lifts off its six posts with everything on it. The supplies are screwed from below: take the plate out with its six screws.
