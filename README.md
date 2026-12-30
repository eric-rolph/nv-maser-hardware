# NV Maser "Tricorder" hardware

Design files for two instruments that do not exist yet:

- **A hand-guided probe** that rests on the skin and measures the tissue below it by magnetic resonance, from one side. It is designed to tell tissue types apart down to 15 mm, and to measure how much signal comes back down to 20 mm.
- **A room-temperature diamond maser** in its own case. A maser is a laser for microwaves.

> [!IMPORTANT]
> **Nothing has been built or measured.** This is a research design, not a medical device. The probe cannot be built from this repository yet: its head and all safety circuits are still to be designed. No part of it may touch a person before the checks in section 10.3 of the [design basis](https://github.com/eric-rolph/nv-maser-twin/blob/main/docs/design-basis/DESIGN_BASIS.md) have been passed and recorded.

## Three units

| Unit | What it does |
|---|---|
| **Head** | The part that touches the skin: a plate of 64 stock magnet cubes, a coil that sends and receives, and a transistor preamplifier |
| **Base unit** | On a 2 m cable: the console that sends the pulses and records the echoes, the transmitter, the amplifiers for the position coils, and the power supplies |
| **Maser module** | A separate experiment that is meant to amplify microwaves. It stands at least 3.2 m from the head and does not help the images |

The first concept had the maser inside the probe. That could not have worked, so its drawings, boards and firmware were removed in December 2026. The simulation repository, [nv-maser-twin](https://github.com/eric-rolph/nv-maser-twin), holds the models and the reasons.

The requirements, and the numbers that the units share, come from [spec/design_basis.yaml](spec/design_basis.yaml), a copy of the file in the simulation repository. Other sizes are chosen in each design folder, with their source.

## Where each part stands

| Part | State |
|---|---|
| Base unit: [enclosure](cad/base-unit/README.md), [wiring](docs/wiring/base-unit.md), [amplifier for the position coils](pcb/gradient-amp/README.md) | Drawn, not built, and no workshop has quoted it. The amplifier is an open design by others with our changes, simulated but not redrawn here. 53 of the 63 lines of the parts list are unchecked: nobody has confirmed the part number or the price |
| Maser: [light detector that keeps it on frequency](docs/wiring/maser-detect.md), [microwave chain](docs/wiring/microwave-chain.md) | The light collector is drawn. The microwave chain is a wiring plan for bought modules. 14 of 27 lines are unchecked |
| Test equipment: [small probe that maps the field of the maser magnet](docs/wiring/micro-probe.md) | Drawn, with one small circuit board. 17 of 21 lines are unchecked |
| Maser: driver board for its field coils | Unfinished: not all tracks are routed. It is on the branch [`advance/pkg-hw-maser-driver`](https://github.com/eric-rolph/nv-maser-hardware/tree/advance/pkg-hw-maser-driver). Do not order it |
| Head: housing, magnet cassette, coil, circuit boards | Not started. Several simulations show requirements that are not met, and the changes they call for are not decided |
| Safety circuits: temperature, radio power, coil current, laser interlock | Not started. **Without them the base unit must not drive a head** |
| Maser: magnet, resonator, optics, laser enclosure | Not started |
| Firmware, operating software, assembly guides, bench tests | Not started |

## Safety

Read this before you order, assemble or power anything. The forces, fields, voltages and temperatures are model results, and the list may be incomplete. There is no assembly guide yet: do not assemble either magnet from these files. "Head" always means the head of the probe.

| Hazard | What to know |
|---|---|
| **MRI rooms** | Never take the head into a room with an MRI scanner. A 1.5 T scanner would twist it with 227 N m |
| **Crushing** | The finished head pulls towards a thick steel table with more than 250 N (25 kg). Without its housing the magnet comes closer to steel and pulls much harder: 451 N at a gap of 2.6 mm, and more as the gap closes. The two halves of the maser magnet push each other apart with 251 N. Loose cubes crush fingers. Use non-magnetic tools and eye protection |
| **Flying steel** | Keep loose steel objects at least 0.22 m away from the head and steel surfaces at least 35 mm. Store the head in a cap that keeps steel 35 mm away |
| **Implants** | People with a pacemaker or any other implant must stay more than 0.4 m away from the magnet of the head, also while it is packed. At that distance its field falls to 0.5 mT, about ten times the field of the Earth |
| **Laser** | The maser module is pumped by two green Class 4 lasers. The beam and its reflections can blind. Their enclosure and interlock are not designed yet. Do not run a pump laser without them |
| **Electricity** | The base unit is connected to the mains and holds an isolated 118 V AC circuit. Both can kill, and an earth-leakage breaker (RCD or GFCI) does not trip on a fault in the isolated circuit. Capacitors stay charged after it is switched off: pull the plug, wait 30 s and measure them. The coil in the head sees more than 300 V during a pulse |
| **Heat and radio power** | In normal use the surface that touches the skin can pass the 41 °C limit for skin. If the transmitter or an amplifier of the position coils sticks on, it burns: up to 68 °C after a minute. Bare parts of the coil circuit can burn at once. The circuits that must stop this are not designed yet |
| **Radio rules** | The 20 mm depth transmits at 2.186 MHz. US rules prohibit such equipment between 2.170 and 2.194 MHz ([47 CFR 18.303](https://www.law.cornell.edu/cfr/text/47/18.303)) |

## Check the files

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). The installation takes about 0.5 GB.

```bash
git clone https://github.com/eric-rolph/nv-maser-hardware.git
cd nv-maser-hardware
uv venv .venv
uv pip install -e ".[dev]"
```

The checks of models, boards and circuits also need [OpenSCAD](https://openscad.org/) and [KiCad](https://www.kicad.org/), which you install yourself. [Verification](docs/VERIFICATION.md#set-up) says how the programs are found.

Run these with the environment's Python: `.venv/bin/python`, or `.venv\Scripts\python.exe` on Windows.

| To do this | Run |
|---|---|
| Check everything that the installed programs allow, in 3 to 12 minutes | `python -m pytest` |
| The same, but a missing program counts as a failure | `python -m pytest --require-tools` |
| Check only the design files | `python -m hwcheck all` |
| Check one area, for example the drawings | `python -m hwcheck cad` |
| Make every drawing, STEP file and board file again. This overwrites the files in your copy | `python -m hwcheck regen --all` |

The checks render the models, compare drawings with parts, look for parts that collide, run KiCad's rule checks on the circuit boards and simulate the circuits. A check whose program is missing is skipped and says so.

A green run means that the files agree with each other and with the design basis. It does not mean that the design works.

## Find your way

| What you want | Where it is |
|---|---|
| Drawings and 3D models | [cad/](cad/) |
| Circuit boards and their simulations | [pcb/](pcb/) |
| Parts lists, one folder per unit | [bom/](bom/README.md) |
| What connects to what | [docs/wiring/](docs/wiring/README.md), with every interface in [interfaces.yaml](docs/wiring/interfaces.yaml) |
| Where to buy, and requests for quotation | [docs/sourcing/](docs/sourcing/README.md) |
| Open objections to the design basis | [spec/change-requests/](spec/change-requests/README.md) |
| What is done and what comes next | [Rebuild plan](https://github.com/eric-rolph/nv-maser-twin/blob/main/docs/design-basis/REBUILD_PLAN.md) in the simulation repository |

[docs/SUBSYSTEMS.md](docs/SUBSYSTEMS.md) and the [old build plan](docs/plans/phase0-1-build-plan.md) describe the first concept and are kept as history.

## License

[MIT](LICENSE) for the files here. The amplifier for the position coils is the [GPA-FHDO](https://github.com/menkueclab/GPA-FHDO), hardware under CERN OHL 1.2 and software under GPL 3. Its files are not copied here, and its authors say that it is not intended for medical use. [third_party/](third_party/README.md) lists what is used from others.
