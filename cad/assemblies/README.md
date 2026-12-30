# cad/assemblies: parts placed together, and stacks that must close

Owner packages: by file, see the table.

| | |
|---|---|
| Unit | all units |
| State | empty: no file of the table exists yet |
| Requirements to meet | REQ-PLT-004, REQ-RFC-002, REQ-SYS-009 |

| Folder | Owner package | Holds |
|---|---|---|
| `README.md` | `hw-gate` | this page |
| `head_stack/` | `hw-head-mech` | cover, screen, former with coil, foil, gradient board, cassette skin, tray, magnet outline and housing; the stack from the skin to the magnet face |
| `maser_module/` | `hw-maser-module` | resonator, optics, sinks and enclosure |
| `maser_core/` | `hw-maser-magnet` | bars, jig, shim tray, coil former, resonator module and stems in the bore |
| `base_unit/` | `hw-base-unit` | panels, mounting plate and the bought modules of the base unit |

A folder has one owner package, and only that package changes it. Nothing has been built or measured: an assembly here is a set of drawings placed together.

## What belongs here

An assembly draws nothing. It places parts that are drawn in the folders of their units, by reference to their models, and declares what must hold between them:

- `assembly.yaml`: the placed parts, the pairs that must not share any volume (by default every pair) and the clearances that must be kept;
- `<name>.stack.yaml`: sums of thicknesses along one line that must equal a total, each thickness read from the design basis by its key or written by the parameter library of the unit.

## When it is finished

An assembly is finished when every part of it is a model that passes its own cases, its `::interference` case reports 0 mm3 for every pair, every declared clearance holds, and every stack closes within its tolerance with no layer of zero thickness. A stack or a pair that does not close is not adjusted to pass: the owner files a change request ([spec/change-requests](../../spec/change-requests/README.md)).

The format of both files, with a worked example of each, is in [docs/VERIFICATION.md](../../docs/VERIFICATION.md#an-assembly).
