"""Write the testbench of one gradient channel at the operating current.

The channel of ``../gradient_channel.py`` drives the winding along the more resistive axis
(Gy, copper at 60 C) and the pair of the tether from 0 to just above the operating
current of the design basis. ``hwcheck.yaml`` holds what must be measured.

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

HEADROOM = 1.0125  # the command stands this much above the operating current, for the tolerance of the shunt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=HERE)
    basis = spec.load()
    current = basis.value("grad_current_operating_max_A") * HEADROOM
    resistance, inductance = channel.load("y", temperature_c=60.0)
    testbench = channel.circuit(
        "channel_tb",
        "Gradient channel at the operating current into Gy at 60 C and the tether",
        load_r=resistance,
        load_l=inductance,
        dac_v=channel.V_REFERENCE - current / channel.amperes_per_volt(),
        width_s=basis.value("grad_pulse_length_s"),
    )
    writer.write(testbench, None, parser.parse_args().out_dir)


if __name__ == "__main__":
    main()
