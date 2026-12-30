"""Check that the pinned gradient amplifier design still holds what a builder needs.

    python pcb/gradient-amp/check_upstream.py                     ask GitHub for the file list of the pinned commits
    python pcb/gradient-amp/check_upstream.py --clone <folder>    read a clone instead (git -C <folder> ls-tree)
    python pcb/gradient-amp/check_upstream.py --write             write manifest.json anew from GitHub

``manifest.json`` lists every file of the design that this package relies on, with its
size and its Git object name, which is a hash of its content: a file that was changed,
moved or removed is found. The pinned commit cannot change; what can happen is that the
repository disappears, and then the clone that the builder made is what is left.

The gate does not reach the network, so this script is run by hand and at the start of a
build. The tests hold ``manifest.json`` to what a fabrication set needs.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "manifest.json"
CAM = "GPA PCB files/CAMOutputs 1.2"
# What the files are for. A path that ends in '/' takes every file below it.
WANTED = {
    "GPA-FHDO": {
        "fabrication": [f"{CAM}/GerberFiles/", f"{CAM}/DrillFiles/"],
        "parts list": ["docs/tables/bom_1.2.csv", f"{CAM}/Assembly/"],
        "schematic": [
            "GPA PCB files/GPA_dortmund.kicad_sch",
            "GPA PCB files/GPA_dortmund_1.kicad_sch",
            "GPA PCB files/GPA_dortmund_2.kicad_sch",
            "GPA PCB files/GPA_dortmund_3.kicad_sch",
            "GPA PCB files/GPA_dortmund_4.kicad_sch",
            "GPA PCB files/GPA_dortmund_5.kicad_sch",
        ],
        "layout": ["GPA PCB files/GPA_dortmund.kicad_pcb"],
        "licence": ["LICENSE for hardware.txt", "LICENSE for software.txt"],
        "guide": ["docs/pages/", "TODO.txt", "testcode.ino/testcode.ino.ino"],
    },
    "GPA-RP-Adapter": {
        "schematic": ["GPA-RP-Adapter/GPA-RP-Adapter.sch"],
        "layout": ["GPA-RP-Adapter/GPA-RP-Adapter.kicad_pcb"],
        "licence": ["cern_ohl_w_v2.txt"],
        "guide": ["README.md"],
    },
}
PINS = {
    "GPA-FHDO": ("menkueclab/GPA-FHDO", "a41dcc6eee76add7220592124cc5ee3170b07bb8", "CERN-OHL-1.2"),
    "GPA-RP-Adapter": ("menkueclab/GPA-RP-Adapter", "a19ebcac98d226faf494c5f480bc912eae1e7aad", "CERN-OHL-W-2.0"),
}


def tree_from_github(repository: str, commit: str) -> dict[str, dict]:
    url = f"https://api.github.com/repos/{repository}/git/trees/{commit}?recursive=1"
    with urllib.request.urlopen(url, timeout=60) as answer:  # noqa: S310 (a fixed https address)
        listing = json.load(answer)
    if listing.get("truncated"):
        raise SystemExit(f"{repository}: GitHub shortened the file list; use --clone")
    return {
        entry["path"]: {"blob": entry["sha"], "bytes": entry["size"]}
        for entry in listing["tree"]
        if entry["type"] == "blob"
    }


def tree_from_clone(folder: Path, commit: str) -> dict[str, dict]:
    out = subprocess.run(
        ["git", "-C", str(folder), "ls-tree", "-r", "-l", "-z", commit],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    found = {}
    for line in filter(None, out.split("\0")):
        meta, path = line.split("\t", 1)
        _mode, _kind, blob, size = meta.split()
        found[path] = {"blob": blob, "bytes": int(size)}
    return found


def select(name: str, tree: dict[str, dict]) -> list[dict]:
    rows = []
    for kind, patterns in WANTED[name].items():
        for pattern in patterns:
            hits = [p for p in sorted(tree) if p == pattern or (pattern.endswith("/") and p.startswith(pattern))]
            if not hits:
                raise SystemExit(f"{name}: nothing at {pattern}")
            rows += [{"kind": kind, "path": path, **tree[path]} for path in hits]
    return rows


def problems(manifest: dict, trees: dict[str, dict[str, dict]]) -> list[str]:
    found = []
    for design in manifest["designs"]:
        tree = trees.get(design["name"])
        if tree is None:
            continue
        for row in design["files"]:
            there = tree.get(row["path"])
            if there is None:
                found.append(f"{design['name']}: {row['path']} is missing")
            elif (there["blob"], there["bytes"]) != (row["blob"], row["bytes"]):
                found.append(f"{design['name']}: {row['path']} is not the pinned file")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clone", type=Path, help="a clone of GPA-FHDO to read instead of GitHub")
    parser.add_argument("--write", action="store_true", help="write manifest.json from GitHub")
    parser.add_argument("--date", help="with --write: the day the lists were read, YYYY-MM-DD")
    args = parser.parse_args()
    if args.write:
        designs = []
        for name, (repository, commit, licence) in PINS.items():
            files = select(name, tree_from_github(repository, commit))
            designs.append(
                {"name": name, "repository": f"https://github.com/{repository}", "commit": commit,
                 "licence": licence, "files": files}
            )  # fmt: skip
        document = {"read": args.date or "", "designs": designs}
        MANIFEST.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {MANIFEST.name}: " + ", ".join(f"{d['name']} {len(d['files'])} files" for d in designs))
        return 0
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if args.clone:
        trees = {"GPA-FHDO": tree_from_clone(args.clone, PINS["GPA-FHDO"][1])}
    else:
        trees = {name: tree_from_github(repo, commit) for name, (repo, commit, _licence) in PINS.items()}
    found = problems(manifest, trees)
    print("\n".join(found) if found else f"every pinned file is there in {', '.join(trees)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
