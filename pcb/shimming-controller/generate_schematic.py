"""Schematic-as-code for the 8-channel NV Maser Active Shimming Controller.

Uses inline SKiDL TEMPLATE parts so it runs with only ``skidl`` installed (no
external KiCad symbol library required) and emits ``shimming-controller.net``.

Usage:
    pip install skidl
    python generate_schematic.py
"""

from __future__ import annotations


def build() -> None:
    from skidl import TEMPLATE, Net, Part, Pin, generate_netlist

    # --- inline template parts -------------------------------------------- #
    mcu_part = Part(
        name="STM32H743VIT6",
        ref_prefix="U",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="VDD", func=Pin.types.PWRIN),
            Pin(num=2, name="GND", func=Pin.types.PWRIN),
            Pin(num=3, name="SPI_SCK", func=Pin.types.OUTPUT),
            Pin(num=4, name="SPI_MOSI", func=Pin.types.OUTPUT),
            Pin(num=5, name="SPI_CS", func=Pin.types.OUTPUT),
            Pin(num=6, name="I2C_SCL", func=Pin.types.OUTPUT),
            Pin(num=7, name="I2C_SDA", func=Pin.types.BIDIR),
        ],
    )
    dac_part = Part(
        name="DAC8568",
        ref_prefix="U",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="AVDD", func=Pin.types.PWRIN),
            Pin(num=2, name="GND", func=Pin.types.PWRIN),
            Pin(num=3, name="SCLK", func=Pin.types.INPUT),
            Pin(num=4, name="DIN", func=Pin.types.INPUT),
            Pin(num=5, name="SYNC", func=Pin.types.INPUT),
            *[Pin(num=10 + i, name=f"VOUT{i}", func=Pin.types.OUTPUT) for i in range(8)],
        ],
    )
    driver_part = Part(
        name="SHIM_DRIVER_CH",
        ref_prefix="A",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="VIN", func=Pin.types.INPUT),
            Pin(num=2, name="VP", func=Pin.types.PWRIN),
            Pin(num=3, name="VN", func=Pin.types.PWRIN),
            Pin(num=4, name="IOUT", func=Pin.types.OUTPUT),
            Pin(num=5, name="GND", func=Pin.types.PWRIN),
        ],
    )
    i2c_mux_part = Part(
        name="TCA9548A",
        ref_prefix="U",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="VCC", func=Pin.types.PWRIN),
            Pin(num=2, name="GND", func=Pin.types.PWRIN),
            Pin(num=3, name="SCL", func=Pin.types.INPUT),
            Pin(num=4, name="SDA", func=Pin.types.BIDIR),
            Pin(num=5, name="HALL_BUS", func=Pin.types.BIDIR),
        ],
    )
    conn_shim = Part(
        name="CONN_SHIM_8CH",
        ref_prefix="J",
        dest=TEMPLATE,
        pins=[
            *[Pin(num=i + 1, name=f"COIL{i}", func=Pin.types.PASSIVE) for i in range(8)],
            Pin(num=9, name="RET", func=Pin.types.PASSIVE),
        ],
    )
    conn_hall = Part(
        name="CONN_HALL_4X4",
        ref_prefix="J",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="VCC", func=Pin.types.PWRIN),
            Pin(num=2, name="GND", func=Pin.types.PWRIN),
            Pin(num=3, name="BUS0", func=Pin.types.BIDIR),
            Pin(num=4, name="BUS1", func=Pin.types.BIDIR),
        ],
    )

    # --- instances -------------------------------------------------------- #
    u1 = mcu_part(value="STM32H743VIT6")
    u2 = dac_part(value="DAC8568ICPW")
    u3 = i2c_mux_part(value="TCA9548APWR_0")
    u4 = i2c_mux_part(value="TCA9548APWR_1")
    drivers = [driver_part(value=f"OPA548_CH{i}") for i in range(8)]
    j2 = conn_shim(value="SHIM_COILS_8CH")
    j3 = conn_hall(value="HALL_ARRAY_4X4")

    # --- power nets ------------------------------------------------------- #
    gnd = Net("GND")
    v33 = Net("+3V3")
    v5_ana = Net("+5V_ANA")
    v12p = Net("+12V")
    v12n = Net("-12V")

    u1["VDD"] += v33
    u2["AVDD"] += v5_ana
    u3["VCC"] += v33
    u4["VCC"] += v33
    j3["VCC"] += v33
    j2["RET"] += gnd

    for part in (u1, u2, u3, u4, j3, *drivers):
        part["GND"] += gnd

    # --- SPI: MCU -> 16-bit 8-ch DAC ------------------------------------- #
    Net("SPI_SCK")[:] += u1["SPI_SCK"], u2["SCLK"]
    Net("SPI_MOSI")[:] += u1["SPI_MOSI"], u2["DIN"]
    Net("SPI_CS_DAC")[:] += u1["SPI_CS"], u2["SYNC"]

    # --- I2C: MCU -> Dual Mux -> 16 Hall sensors -------------------------- #
    scl = Net("I2C_SCL")
    sda = Net("I2C_SDA")
    scl += u1["I2C_SCL"], u3["SCL"], u4["SCL"]
    sda += u1["I2C_SDA"], u3["SDA"], u4["SDA"]
    Net("HALL_BUS_0")[:] += u3["HALL_BUS"], j3["BUS0"]
    Net("HALL_BUS_1")[:] += u4["HALL_BUS"], j3["BUS1"]

    # --- 8 Analog Current-Driver Channels --------------------------------- #
    for i, drv in enumerate(drivers):
        drv["VP"] += v12p
        drv["VN"] += v12n
        Net(f"DAC_VOUT{i}")[:] += u2[f"VOUT{i}"], drv["VIN"]
        Net(f"COIL{i}_OUT")[:] += drv["IOUT"], j2[f"COIL{i}"]

    generate_netlist(file_="shimming-controller.net")
    print("Wrote shimming-controller.net")


if __name__ == "__main__":
    try:
        build()
    except ImportError:
        raise SystemExit(
            "SKiDL is required: pip install skidl\n"
            "This script emits a KiCad netlist (shimming-controller.net) with "
            "no external symbol-library dependency."
        )
