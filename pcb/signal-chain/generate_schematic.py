"""SKiDL schematic-as-code for the Parametric Varactor Up-Conversion & Maser Readout Chain."""

from __future__ import annotations


def build() -> None:
    from skidl import TEMPLATE, Net, Part, Pin, generate_netlist

    varactor_upconv = Part(
        name="VARACTOR_PARAMETRIC_UPCONV",
        ref_prefix="D",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="IF_NMR", func=Pin.types.INPUT),
            Pin(num=2, name="LO_PUMP", func=Pin.types.INPUT),
            Pin(num=3, name="RF_USB", func=Pin.types.OUTPUT),
            Pin(num=4, name="GND", func=Pin.types.PWRIN),
        ],
    )
    mixer = Part(
        name="RF_MIXER",
        ref_prefix="U",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="IF", func=Pin.types.BIDIR),
            Pin(num=2, name="LO", func=Pin.types.INPUT),
            Pin(num=3, name="RF", func=Pin.types.BIDIR),
            Pin(num=4, name="GND", func=Pin.types.PWRIN),
        ],
    )
    circ = Part(
        name="CIRCULATOR_3P",
        ref_prefix="CR",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="P1_IN", func=Pin.types.INPUT),
            Pin(num=2, name="P2_CAV", func=Pin.types.BIDIR),
            Pin(num=3, name="P3_OUT", func=Pin.types.OUTPUT),
        ],
    )
    amp = Part(
        name="RF_LNA",
        ref_prefix="U",
        dest=TEMPLATE,
        pins=[
            Pin(num=1, name="IN", func=Pin.types.INPUT),
            Pin(num=2, name="OUT", func=Pin.types.OUTPUT),
            Pin(num=3, name="VCC", func=Pin.types.PWRIN),
            Pin(num=4, name="GND", func=Pin.types.PWRIN),
        ],
    )
    coax = Part(
        name="CONN_SMA",
        ref_prefix="J",
        dest=TEMPLATE,
        pins=[Pin(num=1, name="SIG", func=Pin.types.PASSIVE), Pin(num=2, name="GND", func=Pin.types.PWRIN)],
    )

    j_nmr = coax(value="NMR_2MHZ_IN")
    j_cav = coax(value="MASER_CAVITY_1470MHZ")
    j_bb = coax(value="BASEBAND_ADC_OUT")
    d_up = varactor_upconv(value="MA46H200_VARACTOR_UPCONV")
    u_lo = amp(value="ADF4351_LO_PLL")
    cr1 = circ(value="SKYFR-001800_CIRC")
    u_lna = amp(value="TQP3M9037_LNA")
    u_dn = mixer(value="ADE-25MH+_DOWN")

    gnd = Net("GND")
    v5 = Net("+5V")
    nmr_in, lo_1468, up_1470, cav_port, maser_out, lna_out, bb_out = (
        Net(n)
        for n in ("NMR_IN", "LO_1468MHZ", "UP_1470MHZ", "CAV_PORT", "MASER_OUT", "LNA_OUT", "BB_OUT")
    )

    j_nmr["SIG"] += nmr_in
    nmr_in += d_up["IF_NMR"]
    u_lo["OUT"] += lo_1468
    lo_1468 += d_up["LO_PUMP"], u_dn["LO"]
    d_up["RF_USB"] += up_1470
    up_1470 += cr1["P1_IN"]
    cr1["P2_CAV"] += cav_port
    cav_port += j_cav["SIG"]
    cr1["P3_OUT"] += maser_out
    maser_out += u_lna["IN"]
    u_lna["OUT"] += lna_out
    lna_out += u_dn["RF"]
    u_dn["IF"] += bb_out
    bb_out += j_bb["SIG"]

    for p in (u_lo, u_lna):
        p["VCC"] += v5
    for p in (j_nmr, j_cav, j_bb, d_up, u_lo, u_lna, u_dn):
        p["GND"] += gnd

    generate_netlist(file_="signal-chain.net")
    print("Wrote signal-chain.net")


if __name__ == "__main__":
    try:
        build()
    except ImportError:
        raise SystemExit("SKiDL is required: pip install skidl")
