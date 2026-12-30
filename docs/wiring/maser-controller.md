# Maser controller: processor board, driver board and the coils of the magnet

Owner package: `hw-maser-driver`

| | |
|---|---|
| Unit | maser research module |
| Interfaces | IF-10 ([interfaces.yaml](interfaces.yaml)) |
| Boards | NUCLEO-H753ZI, and the driver board [pcb/maser-driver](../../pcb/maser-driver/README.md) |
| Requirements | REQ-ELE-001, REQ-SHM-002, REQ-LCK-001, REQ-LCK-003 |

Nothing has been built or measured. How the driver board works and what its numbers rest on is in its [DESIGN.md](../../pcb/maser-driver/DESIGN.md).

The gate compares the table of pins below with the layout and with `pcb/maser-driver/nucleo.py`, the one list that the schematic is made from (`tests/boards/test_maser_driver_board.py`).

## How the two boards stand

The driver board lies on top. Its two sockets J1 and J2 are soldered on the **underside** and take the morpho headers CN11 and CN12 of the processor board, which hangs below. The Ethernet jack and the two buttons of the processor board stick out on the left, its ST-LINK connector and the jumper field on the right. Four spacers join the boards at the holes of the processor board.

Set the jumper JP2 of the processor board to `5V_EXT` (pins 5-6, UM2407 section 7.4.3): it is fed from the +5 V of the driver board. The USB connector then carries data only.

## Pins between processor and driver board

Pin names of the connectors: table 22 of the ST manual UM2407 Rev 6. ADC functions: the pin tables of the STM32H753ZI as KiCad's symbol library 10.0.9 holds them.

| Signal | Processor pin | Connector | Pin | Function | Direction |
|---|---|---|---|---|---|
| `ADC_1` | PF9 | CN11 | 56 | ADC3_INP2 | in |
| `ADC_2` | PF8 | CN11 | 54 | ADC3_INP7 | in |
| `ADC_3` | PC0 | CN11 | 38 | ADC3_INP10 | in |
| `ADC_4` | PC3 | CN11 | 37 | ADC3_INP1 | in |
| `ADC_5` | PC2 | CN11 | 35 | ADC3_INP0 | in |
| `ADC_6` | PA0 | CN11 | 28 | ADC1_INP16 | in |
| `ADC_7` | PF7 | CN11 | 11 | ADC3_INP3 | in |
| `ADC_8` | PF6 | CN11 | 9 | ADC3_INP8 | in |
| `ADC_9` | PF10 | CN12 | 42 | ADC3_INP6 | in |
| `ADC_VREF` | PF5 | CN12 | 36 | ADC3_INP4 | in |
| `ADC_DISC` | PA3 | CN12 | 37 | ADC1_INP15 | in |
| `MOD_DAC` | PA4 | CN11 | 32 | DAC1_OUT1 | out |
| `SPI_SCK` | PE2 | CN11 | 46 | SPI4_SCK | out |
| `SPI_MISO` | PE5 | CN11 | 50 | SPI4_MISO | in |
| `SPI_MOSI` | PE6 | CN11 | 62 | SPI4_MOSI | out |
| `CS_SHIM` | PE4 | CN11 | 48 | GPIO | out |
| `CS_LOCK` | PE3 | CN11 | 47 | GPIO | out |
| `ARM` | PG2 | CN11 | 42 | GPIO | out |
| `TRIP_MCU` | PG3 | CN11 | 44 | GPIO | in |
| `FAULT_N` | PD7 | CN11 | 45 | GPIO | in |
| `ILK_MCU` | PG1 | CN11 | 58 | GPIO | in |
| `GATE_MCU` | PG0 | CN11 | 59 | GPIO | out |

Direction is seen from the processor. Supplies on the connectors: ground on every pin that the manual names GND or AGND, +3.3 V from the processor board on CN11 pin 16, +5 V to the processor board on CN11 pin 6.

**Pins that the processor board uses itself and that this board leaves alone:** the Ethernet interface (PA1, PA2, PA7, PB13, PC1, PC4, PC5, PG11, PG13), the USB interface (PA8 to PA12), the ST-LINK serial port (PD8, PD9), the debug port (PA13, PA14, PB3), the lights (PB0, PB14, PE1) and the button (PC13).

## Lines

| Line | Meaning |
|---|---|
| `ARM` | PG2 | CN11 | 42 | GPIO | out |
| `TRIP_MCU` | PG3 | CN11 | 44 | GPIO | in |
| `FAULT_N` | PD7 | CN11 | 45 | GPIO | in |
| `CS_SHIM` | PE4 | CN11 | 48 | GPIO | out |
| `CS_LOCK` | PE3 | CN11 | 47 | GPIO | out |
| `MOD_DAC` | PA4 | CN11 | 32 | DAC1_OUT1 | out |
| `GATE_MCU` | PG0 | CN11 | 59 | GPIO | out |
| `ILK_MCU` | PG1 | CN11 | 58 | GPIO | in |

Both converters wake at mid-scale with their references on. Do not write to their GAIN registers: another gain moves the point of zero current.

## Channels

| Channel | Coil | Terminal | Converter output | Read-back |
|---|---|---|---|---|
| 1 to 8 | shim mode of the same number, in the order of the winding table | J101 to J801 | `OUT0` to `OUT7` of U1 | `ADC_1` to `ADC_8` |
| 9 | lock pair, both coils in series | J901 | U2 | `ADC_9` |

Code above mid-scale: current leaves the terminal marked **+**, runs through the coil and returns into the terminal marked **-**. The scale is in [DESIGN.md](../../pcb/maser-driver/DESIGN.md), section "Scale and calibration".

Coil leads: a twisted pair per channel, AWG 24 or thicker, 0.6 m or less from the board to the terminal block of the coil former. The design allows 0.1 ohm for the pair; more than 0.3 ohm eats into the fault window of a shim channel. **Never join two channels, a coil lead or its screen to ground or to the chassis**: the return of every coil is measured, and a grounded lead trips the board.

The driver board carries the collector tabs of its transistors on +5 V and -5 V. Keep the board, its sockets and its supplies outside the stray field of the magnet; only the twisted pairs enter it.

## Other connectors

| Connector | Signal | Level |
|---|---|---|
| J3 | supply | +5 V, ground, -5 V, 3 A each. Two isolated supplies, the second with its plus on ground. Both within 5 %. |
| J4 | discriminator, from the detector module ([maser-detect.md](maser-detect.md)) | 0 to 10 V into 100 kohm; read as 2.70 V down to 0.30 V at `ADC_DISC`; low-pass at 20 kHz; 15 V does no harm |
| J5 | modulation, to the synthesiser | sine, up to 1.6 V amplitude behind 47 ohm |
| J6 | laser interlock report ([interlock.md](interlock.md)) | an isolated contact or an open collector to ground, closed while the chain is closed; 0.7 mA at 3.3 V |
| J7 | gate, to the trigger input of the synthesiser | 3.3 V logic behind 47 ohm |

The screens of J4, J5 and J7 are the ground of the driver board. The modulation and gate levels suit the source only once its input ranges have been read: `hw-maser-detect` marks them UNVERIFIED.

## Order of switching on

1. Supplies on, laser off. `TRIP_MCU` is high, no output carries current.
2. The firmware writes both converters to mid-scale, reads them back where it can, and reads all nine monitors: each must show zero.
3. The firmware raises `ARM`.
4. **Self test, once after every arming:** 0.6 of the rated current on every channel in turn, for 20 ms. A coil that is open or shorted can only be seen while current is commanded; below 0.13 A on a shim channel and 0.2 A on the lock channel a short stays unseen.
5. The monitors must agree with the commands. Then the slow setting of the shims and the lock begin.

## What the protocol file of the twin has to state

`spec/twin_exports/firmware/protocol.yaml` does not exist yet. When it comes, it has to agree with this page: word length 16 bits, straight binary, mid-scale for no current; channel order as above; the read-back and discriminator pins above; no value written faster than the converters settle (5 us).
