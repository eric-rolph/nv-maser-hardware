# docs/sourcing: requests for quotation and sourcing notes

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | all units |
| State | the template, one request (RF amplifier) and the notes of the base unit and of the maser's detection chain exist; no request has been sent |
| Requirements to meet | REQ-GMD-007, REQ-RES-006, REQ-RES-008 |

| File | Owner package | Holds |
|---|---|---|
| `README.md`, `TEMPLATE_request_for_quotation.md` | `hw-gate` | this page; the form of a request for quotation |
| `head-mechanics.md` | `hw-head-mech` | made parts of the head and of its magnet |
| `diamond.md`, `ring.md`, `rods.md`, `optics.md` | `hw-maser-module` | the diamond plates and their cutting, the ceramic ring, the sapphire rods, the pump optics |
| `bars.md`, `shim-cubes.md` | `hw-maser-magnet` | the magnet bars and the shim cubes |
| `head-electronics.md` | `hw-head-electronics` | boards and parts of the head electronics |
| `console.md`, `rf-amplifier.md`, `gradient-amplifier.md` | `hw-base-unit` | the bought modules of the base unit |
| `safety-relay.md` | `hw-base-safety` | the relay of the trip board |
| `maser-driver.md` | `hw-maser-driver` | the driver board and its parts |
| `detector.md`, `microwave.md` | `hw-maser-detect` | the detector and the bought microwave modules |

A file has one owner package, and only that package changes it. A request for quotation (`request_<part>.md`) belongs to the package that owns the parts-list line it serves. The folder was laid out by `hw-foundation`, which removed the designs of the retired concept; every number comes from the vendored design basis (`spec/design_basis.yaml`), which states that nothing has been built or measured.

## What belongs here

- **A request for quotation** for every parts-list line whose status is `quotation`: a copy of [TEMPLATE_request_for_quotation.md](TEMPLATE_request_for_quotation.md), named `request_<part>.md`, that states the specification, the quantity, the acceptance test and the delivery. The line names the file in its notes, and the gate refuses a line whose request is missing or not filled in (`<parts list>::lint`).
- **One page per kind of part that cannot be bought from a catalogue page**: who was asked, on which day, and what was answered. The pages replace `docs/research/diamond-and-cavity-sourcing.md`, which describes the retired concept.

## When it is finished

A page is finished when every statement about a supplier names the page or the quotation it comes from and its date. What could not be opened or was not answered is marked UNVERIFIED. Nothing has been ordered.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../VERIFICATION.md).
