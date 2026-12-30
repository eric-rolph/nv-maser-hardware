"""What the three predictions share: the parameter library, constants and the results file."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import detect_params as params  # noqa: E402

E_CHARGE = 1.602176634e-19
K_B = 1.380649e-23
H = 6.62607015e-34
C0 = 299792458.0
MU0 = 4e-7 * np.pi
GAMMA_P = 267.52218744e6  # proton, rad/s/T
GAMMA_E_HZ = 28.025e9  # NV electron spin, Hz/T (CODATA g of the free electron x 1.0003)
SEED = 20261229


def spin_return_rate() -> float:
    """Rate at which the spins return without drive, 1/s: half the pump rate and 1/T1."""
    t1 = params.basis("diamond_t1_at_max_temperature_model_s")
    return 0.5 * params.basis("pump_rate_min_per_s") + 1 / t1


def rounded(value):
    """Six significant digits: the file is then the same on any machine."""
    if isinstance(value, dict):
        return {key: rounded(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(item) for item in value]
    if isinstance(value, (float, np.floating)):
        return float(f"{float(value):.6g}")
    if isinstance(value, np.integer):
        return int(value)
    return value


def main(name: str, run) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="a tenth of the samples")
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    start = time.perf_counter()
    result = run(quick=args.quick)
    doc = {
        "script": f"cad/maser-detect/analysis/{name}.py",
        "nature": "prediction; nothing here has been built or measured",
        "basis_id": params.basis_id(),
        "seed": SEED,
        "quick": args.quick,
        "versions": {"python": platform.python_version(), "numpy": np.__version__},
        "run_time_s": time.perf_counter() - start,
        **result,
    }
    text = json.dumps(rounded(doc), indent=1) + "\n"
    (args.out_dir / f"{name}.results.json").write_text(text, encoding="utf-8", newline="\n")
    print(text)
