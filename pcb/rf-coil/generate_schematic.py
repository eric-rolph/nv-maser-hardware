"""SKiDL schematic-as-code for the Surface RF Coil + T/R Switch PCB."""

from __future__ import annotations


def build() -> None:
    from skidl import TEMPLATE, Net, Part, Pin, generate_netlist

    cap = Part(
        name="C_NONMAG",
        ref_prefix="C",
        dest=TEMPLATE,
        pins=[Pin(num=1, name="A", func=Pin.types.PASSIVE), Pin(num=2, name="B", func=Pin.types.PASSIVE)],
    )
    ind = Part(
        name="L_SPIRAL",
        ref_prefix="L",
        dest=TEMPLATE,
        pins=[Pin(num=1, name="A", func=Pin.types.PASSIVE), Pin(num=2, name="B", func=Pin.types.PASSIVE)],
    )
    sw = Part(
        name="PIN_TR_SWITCH",
        ref_prefix="D",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="TX", func=Pin.types.INPUT),
            Pin(num=2, name="ANT", func=Pin.types.BIDIR),
            Pin(num=3, name="RX", func=Pin.types.OUTPUT),
            Pin(num=4, name="GND", func=Pin.types.PWRIN),
        ],
    )
    coax = Part(
        name="CONN_SMA",
        ref_prefix="J",
        dest=TEMPLATE,
        pins=[Pin(num=1, name="SIG", func=Pin.types.PASSIVE), Pin(num=2, name="GND", func=Pin.types.PWRIN)],
    )

    j_tx = coax(value="SMA_TX_IN")
    j_rx = coax(value="SMA_RX_OUT")
    d1 = sw(value="MA4P7104_TR_SW")
    c_match = cap(value="2.2nF_NP0")
    c_tune = cap(value="6.8nF_ATC100B")
    l_coil = ind(value="SPIRAL_30MM_5T")

    gnd = Net("GND")
    tx_in, coil_node, rx_out = Net("TX_IN"), Net("COIL_HOT"), Net("RX_OUT")

    j_tx["SIG"] += tx_in
    tx_in += d1["TX"]
    d1["ANT"] += c_match["A"]
    c_match["B"] += coil_node
    coil_node += c_tune["A"], l_coil["A"]
    c_tune["B"] += gnd
    l_coil["B"] += gnd
    d1["RX"] += rx_out
    rx_out += j_rx["SIG"]

    for p in (j_tx, j_rx, d1):
        p["GND"] += gnd

    generate_netlist(file_="rf-coil.net")
    print("Wrote rf-coil.net")


if __name__ == "__main__":
    try:
        build()
    except ImportError:
        raise SystemExit("SKiDL is required: pip install skidl")
