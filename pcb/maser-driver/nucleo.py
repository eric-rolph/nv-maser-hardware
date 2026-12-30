"""The morpho connectors of the NUCLEO-H753ZI and the signals this board takes from them.

The pin names are table 22 of the ST user manual UM2407 Rev 6 (Nucleo-144
boards MB1364, which include the NUCLEO-H753ZI), read 2026-12-29 at
https://www.st.com/resource/en/user_manual/um2407-stm32h7-nucleo144-boards-mb1364-stmicroelectronics.pdf .
The places of the headers are figure 6 of the same manual: pins 1 of CN11 and
of CN12 in one line, 60.96 mm apart (63.5 mm between the outer rows).

``SIGNALS`` is the one list of the connections between board and processor:
the schematic, the wiring page and the check of the wiring page read it.
"""

from __future__ import annotations

PITCH_MM = 2.54
CONNECTOR_DISTANCE_MM = 60.96
ROWS = 35

_CN11 = """
PC10 PC11 PC12 PD2 3V3_VDD 5V_EXT BOOT0 GND PF6 NC PF7 IOREF PA13 NRST PA14 3V3 PA15 5V GND GND
PB7 GND PC13 VIN PC14 NC PC15 PA0 PH0 PA1 PH1 PA4 VBAT PB0 PC2 PC1 PC3 PC0 PD4 PD3
PD5 PG2 PD6 PG3 PD7 PE2 PE3 PE4 GND PE5 PF1 PF2 PF0 PF8 PD1 PF9 PD0 PG1 PG0 GND
PE1 PE6 PG9 PG15 PG12 PG10 NC PG13 PD9 PG11
""".split()
_CN12 = """
PC9 PC8 PB8 PC6 PB9 PC5 VREFP 5V_USB_STLK GND PD8 PA5 PA12 PA6 PA11 PA7 PB12 PB6 PB11 PC7 GND
PA9 PB2 PA8 PB1 PB10 PB15 PB4 PB14 PB5 PB13 PB3 AGND PA10 PC4 PA2 PF5 PA3 PF4 GND PE8
PD13 PF10 PD12 PE7 PD11 PD14 PE10 PD15 PE12 PF14 PE14 PE9 PE15 GND PE13 PE11 PF13 PF3 PF12 PF15
PG14 PF11 GND PE0 PD10 PG8 PG7 PG5 PG4 PG6
""".split()
PINS = {"CN11": _CN11, "CN12": _CN12}
if any(len(names) != 2 * ROWS for names in PINS.values()):
    raise ValueError("a morpho connector has 70 pins")

# The read-backs of the shim channels are assigned from left to right, so that their tracks do not cross.
# signal of the board: (processor pin, connector, pin of the connector, function, direction seen from the processor)
SIGNALS: dict[str, tuple[str, str, int, str, str]] = {
    "ADC_1": ("PF9", "CN11", 56, "ADC3_INP2", "in"),
    "ADC_2": ("PF8", "CN11", 54, "ADC3_INP7", "in"),
    "ADC_3": ("PC0", "CN11", 38, "ADC3_INP10", "in"),
    "ADC_4": ("PC3", "CN11", 37, "ADC3_INP1", "in"),
    "ADC_5": ("PC2", "CN11", 35, "ADC3_INP0", "in"),
    "ADC_6": ("PA0", "CN11", 28, "ADC1_INP16", "in"),
    "ADC_7": ("PF7", "CN11", 11, "ADC3_INP3", "in"),
    "ADC_8": ("PF6", "CN11", 9, "ADC3_INP8", "in"),
    "ADC_9": ("PF10", "CN12", 42, "ADC3_INP6", "in"),
    "ADC_VREF": ("PF5", "CN12", 36, "ADC3_INP4", "in"),
    "ADC_DISC": ("PA3", "CN12", 37, "ADC1_INP15", "in"),
    "MOD_DAC": ("PA4", "CN11", 32, "DAC1_OUT1", "out"),
    "SPI_SCK": ("PE2", "CN11", 46, "SPI4_SCK", "out"),
    "SPI_MISO": ("PE5", "CN11", 50, "SPI4_MISO", "in"),
    "SPI_MOSI": ("PE6", "CN11", 62, "SPI4_MOSI", "out"),
    "CS_SHIM": ("PE4", "CN11", 48, "GPIO", "out"),
    "CS_LOCK": ("PE3", "CN11", 47, "GPIO", "out"),
    "ARM": ("PG2", "CN11", 42, "GPIO", "out"),
    "TRIP_MCU": ("PG3", "CN11", 44, "GPIO", "in"),
    "FAULT_N": ("PD7", "CN11", 45, "GPIO", "in"),
    "ILK_MCU": ("PG1", "CN11", 58, "GPIO", "in"),
    "GATE_MCU": ("PG0", "CN11", 59, "GPIO", "out"),
}
for _name, (_pin, _connector, _number, *_rest) in SIGNALS.items():
    if PINS[_connector][_number - 1] != _pin:
        raise ValueError(f"{_name}: {_connector} pin {_number} is {PINS[_connector][_number - 1]}, not {_pin}")

# Supplies that cross the connectors: net of the board -> pins
SUPPLIES = {
    "GND": [("CN11", n + 1) for n, name in enumerate(_CN11) if name == "GND"]
    + [("CN12", n + 1) for n, name in enumerate(_CN12) if name in ("GND", "AGND")],
    "V3V3": [("CN11", 16)],
    "V5_NUCLEO": [("CN11", 6)],
}
