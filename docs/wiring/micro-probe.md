# NMR micro-probe: assembly, wiring, tuning and use

Owner package: `hw-maser-detect`. Serves REQ-SHM-003 (map of the empty bore; tests T-M2 and T-M15). Nothing here has been built or measured. Parts: `cad/maser-detect`, `pcb/probe-tank`, `bom/test-equipment/micro-probe.csv`; numbers: `cad/maser-detect/analysis/probe_precision.py`.

## What it is

A drop of water in a coil of 2 mm, tuned to the proton line at the working field (19.249 MHz). The console plays the same echo train as for imaging and reads the frequency of the echo, which is the field. Coil axis and stem lie along the bore, so the coil always stands across the field.

| | Predicted | Asked |
|---|---|---|
| Error of one point after 10 s, gradient of 75 mT/m | 0.03 uT | |
| The same in the worst gradient, 183 mT/m | 0.11 uT | |
| Left of the drift of the magnet after correction | 0.12 uT | |
| **Noise per point, together** | **0.12 uT** | 0.5 uT or less |
| Position, one sigma, estimate | 32 um | 50 um |
| Tuning as drawn | -0.03 % | within 1 % |
| Air to the shim cubes at the corner of the map | 3.0 mm | - |

**The drift of the magnet is the enemy, not the signal**: 0.1 K moves the field by 17 uT. A map of 38 minutes is only good if every sixth reading is taken at the centre again and the change is taken out between them.

The probe averages the field over about 2 mm along the bore, more than the step of the map. A field that changes with the third power of that distance is therefore read too small. Fit the map with the averaged field functions, not with point values.

## Assembly

1. Wind the coil: 10 turns of enamelled copper 0.1 mm over 2.0 mm, in the middle of a piece of capillary 13 mm long, leads side by side at one end. Fix with a trace of cyanoacrylate.
2. Fill 3 mm of the capillary with the doped water, centred in the coil, no bubble; close both ends with wax. About 1.3 ul of it lies inside the coil.
3. Push the capillary into the former until the coil hangs in the middle of the bay (microscope, 20 um). Lead the wires through the two holes, the far one past the coil on the other side.
4. Solder the leads to L1 of the board, set the front edge into the slot, fix with epoxy. The leads run straight, 5 mm apart; the drawn parts fix their length: 10.3 mm from the near end of the coil to L1, 11.9 mm from the far end. Leads and copper of the board are 22 % of the inductance: a loop left in a wire detunes the probe.
5. Tune (below), then slide the stem over the board and glue the spigot. The two jacks stand out of the back.
6. Clamp the stem in the adapter, 100 mm behind the coil, and the adapter on the stage.

**No steel and no nickel within 40 mm of the coil**: check every part with a strong magnet on a thread first. C1 to C4 are the non-magnetic series.

## Wiring

| From | To | Note |
|---|---|---|
| console transmit output | 20 dB attenuator, then the **30 W bring-up amplifier, 0.1 to 200 MHz** (LZY-22+, `bom/base-unit`) | the attenuator stands ahead of the amplifier: 0.5 W is enough at the probe |
| bring-up amplifier | J1 (TX) | SMA, 50 ohm, no filter in between |
| J2 (RX) | ZFL-500LN+, then console receive input | the 50 ohm amplifier of the bring-up front end is the same type |
| ZFL-500LN+ supply | 15 V, linear | |

The switch is passive. During the pulse D1 conducts and D2 shorts the receiver; the section C5-L2-C6, a quarter wave long, turns that short into 1.5 kohm at the tank. During the echo both are open and the way to the amplifier costs 0.16 dB.

**Not the 100 W amplifier of the head.** REQ-ELE-003 asks it to work at 2 to 3 MHz only; it need not give anything at 19.25 MHz. No filter for 2 to 3 MHz may stand in the transmit or the receive path of this set-up, and the transmit output of the console must be set to 19.25 MHz without its own low-pass for the imaging band.

**Never connect the transmit amplifier without the 20 dB.** 0.5 W gives 1.4 A in the coil; full power would burn the wire.

## Tuning

1. Network analyser on J1 cannot see the tank through D1: use J2, at -20 dBm or less.
2. The dip should lie at 19.25 MHz, 1.3 MHz wide. The coil and the chips may be 5 % off, which moves it by up to 5 %.
3. Exchange C3: more capacitance lowers the frequency, 9 pF by 0.8 %. With coil and chips both 5 % high or both 5 % low it has to be 42 or 141 pF; the values bought, 33 to 180 pF, cover both and leave 0.8 % at most.
4. The dip is wide enough for the whole trim range of the magnet; do not tune again during a map.

## Mapping

1. Try the probe in a known field first: a sealed water sample of a laboratory magnet, or two probes one after the other at the same place.
2. Find the line at the centre with steps of 0.5 mT over the trim range.
3. Echo train: 90 degree pulse 1.7 us, echo spacing 1 ms, 64 echoes, one train every 0.3 s, 10 s per point.
4. 5 x 5 x 5 points over +-1.55 mm along the field and +-1.3 mm in the other two directions. Approach each point from the same side. After every fifth point return to the centre.
5. Keep hands, tools and the pump away; write down the room temperature.
