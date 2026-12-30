# Request for quotation: RF power amplifier for pulses, 2 to 3 MHz

| | |
|---|---|
| Parts list line | `bom/base-unit/rf-amplifier.csv`, part number `BTM00250-AlphaS` or an equal part |
| Owner package | `hw-base-unit` |
| Requirements served | REQ-ELE-003, REQ-RFC-008, REQ-RFC-018, REQ-EMI-005 |
| Asked of | Tomco Technologies, contact page at https://www.tomcorf.com/ ; the same text goes to a second maker |
| Asked on | not sent yet; the date is entered when it is sent |
| Answer | none yet |

## Specification

Values with a key come from the design basis; those marked (R1) stand in its re-issue DB-2026-12-29-R1, those marked (2) are findings of its update 2, which is still being written.

| Field | Asked | From |
|---|---|---|
| Frequency | 2.0 to 3.0 MHz; use at 2.19 to 2.94 MHz | `ele_rf_frequency_range_Hz` (R1), `plate_larmor_Hz` |
| Peak power into 50 ohm | 110 W or more at the connector at less than 1 dB of compression | `rf_peak_power_min_W` is 100 W at the coil; 110 W at the connector (2) |
| Largest power | state it; more than 125 W at the coil is prevented by the drive limiter of the user | `rf_peak_power_max_W` (R1) |
| Pulse length | up to 60 us | `ele_rf_pulse_length_max_s` (R1) |
| Duty | up to 2.5 %, in trains of up to some hundred milliseconds | 1.5 % (R1), 2.5 % (2) |
| Average power | 1.0 W at the coil in use; the amplifier itself 3 W or more | `rf_average_power_limit_W` (R1) |
| Output impedance while driven | between 45 and 100 ohm, resistive, at the output connector: state the measured value | `rf_source_resistance_range_ohm` (R1) |
| Output impedance after the drive ends | the same, for 30 us with the gate still on; never a short; any change of state is over within 30 us after the drive | `rf_source_stated_time_after_pulse_s` (R1), (2) |
| Phase-reversed segment | a burst of about 3 us with reversed phase directly after the pulse at half amplitude; the output current then rises to 1.4 times that of the pulse: linear, without tripping a protection | (2) |
| Start of the pulse | follows a drive that starts at a zero crossing; rise and fall below 0.3 us; state the droop over 60 us | S04 of the twin |
| Blanking | 70 dB or more of gain reduction when gated off | `ele_rf_blanking_min_dB` (R1) |
| Noise at the output, gated off | state it from 2 to 3 MHz; wanted: that of a resistor of 50 ohm at room temperature, within 1 dB | reception through the same coil |
| Gate | logic level, 3.3 V accepted; delay on and off: state it, below 5 us wanted; output off when the gate input is open | trips without software |
| Load | survives any load, open and short included, for the full pulse | the head may be unplugged |
| Supply | one rail of 48 V; 10 mF stand beside the module; average current below 0.5 A; state the current gated off and gated on without drive | `cad/base-unit/budget.json` |
| Converters | none inside; else state each frequency and whether it stops while gated off | REQ-EMI-005 |
| Mechanics | module of 201 x 120 x 60 mm at most, mounted on a plate, cooled by it; RF ground may be the case; no fan | `cad/base-unit/base_unit_params.py` |
| Connectors | state them; SMA or BNC wanted | - |

## Quantity

One, and the price of a second as a spare.

## Acceptance test

By the user on delivery, into a load of 50 ohm with a calibrated attenuator, a digital oscilloscope and a network analyser: peak power at 2.19, 2.44, 2.70 and 2.94 MHz for 60 us at 2.5 % duty (110 W or more); droop (below 0.5 dB); output impedance while driven and for 30 us after it, by a change of the load between 40 and 65 ohm (45 to 100 ohm); gain with the gate off (70 dB below gate on); noise with the gate off with a low-noise receiver; output with the gate input open (off). A unit that misses one of these limits, or a value of its own data sheet, is returned.

## Delivery

To the address in the order, within 12 weeks, in antistatic packing, with the test record of the unit, its manual with the drawing of the mounting holes, and a statement on the converters inside.

## Record

Nothing was sent and nothing was answered. The data of the module on [rf-amplifier.md](rf-amplifier.md) that no opened page shows are marked UNVERIFIED there.
