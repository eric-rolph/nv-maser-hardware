"""Write the testbench of one gradient channel driven beyond its limit.

A fault of the digital side: the output of the DAC stands at the supply of the DAC
(5.5 V, the largest that its data sheet allows) instead of its full scale. The command
is then above the hardware limit, the load is the less resistive winding (Gx, 20 C),
and the current limit of the output devices has to hold.

    python generate_testbench.py [--out-dir <folder>]
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import gradient_channel as channel  # noqa: E402
from hwcheck import spec  # noqa: E402
from pcblib import writer  # noqa: E402

DAC_FAULT_V = 5.5


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=HERE)
    basis = spec.load()
    resistance, inductance = channel.load("x", temperature_c=20.0)
    testbench = channel.circuit(
        "limit_tb",
        "Gradient channel commanded beyond the hardware limit into Gx at 20 C",
        load_r=resistance,
        load_l=inductance,
        dac_v=DAC_FAULT_V,
        width_s=basis.value("grad_pulse_length_s"),
    )
    writer.write(testbench, None, parser.parse_args().out_dir)


if __name__ == "__main__":
    main()
