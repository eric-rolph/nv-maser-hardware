# bom: parts lists, one folder per unit

Owner packages: by folder, see the table.

A parts list here has to end in something a builder can order. The rules for that are data, in [RULES.yaml](RULES.yaml), and the gate applies them to every line. **Nothing on any list has been ordered or received**, and nothing has been built.

| Folder or file | Owner package | Holds |
|---|---|---|
| [head/](head/README.md) | `hw-head-mech`, `hw-head-electronics`, by file | parts of the head |
| [base-unit/](base-unit/README.md) | `hw-base-safety` | parts of the base unit |
| [maser-module/](maser-module/README.md) | `hw-maser-module`, `hw-maser-magnet`, `hw-maser-firmware`, by file | parts of the maser research module |
| [test-equipment/](test-equipment/README.md) | `hw-procedures` | instruments and consumables of the bench procedures |
| `RULES.yaml`, `README.md` | `hw-foundation` | the rules and this page |
| `SUMMARY.md` (not there yet) | `hw-release` | the total over the units, written once at the release |

## A parts list

`bom/<unit>/<name>.csv`, UTF-8, with exactly this header:

```
Part,Manufacturer,MPN,Qty,Source,Unit Price,Currency,Price Date,Status,Notes
```

| Column | Holds | Rule |
|---|---|---|
| `Part` | what the part is | not empty |
| `Manufacturer` | who makes it; `Custom` (or a name starting with it) for a part made to a drawing of this repository | not empty |
| `MPN` | the manufacturer's part number | not empty on a bought line |
| `Qty` | how many are needed | a positive number |
| `Source` | the vendor it is ordered from | not empty on a bought line |
| `Unit Price` | price of one, a plain number | a number, not negative |
| `Currency` | ISO 4217 code of the price | one of the list in `RULES.yaml` |
| `Price Date` | the day the price was read or quoted, `YYYY-MM-DD` | a date |
| `Status` | what is known about part number and price | `verified-page`, `quotation` or `unverified` |
| `Notes` | anything else; with `quotation`, the name of the quotation | not empty with `quotation` |

So a bought line is orderable when it has four things: a manufacturer part number, a vendor, a dated price and a status. A line that lacks one fails the gate.

## The status of a line

| Status | Means |
|---|---|
| `verified-page` | The vendor's page for this part number was opened on the price date and showed this price. Not possible for a part made to a drawing. |
| `quotation` | The price comes from a written quotation, which the notes name. |
| `unverified` | Nobody has checked the part number or the price. |

An `unverified` line is allowed. It is counted and listed by name in the summary of its unit, so nobody can take the total for more than it is. Do not enter a part number or a price that you did not read somewhere: write what you know and mark the line `unverified`.

## What must not be on a list

`RULES.yaml` lists, per unit, kinds of part that the design basis keeps out, each with the requirement that says so: in the head no laser, no switching converter, no fan, no RG316 cable and no steel or ferrite body above the volume limit of REQ-SYS-004; in no unit a Hall sensor; in the imaging path no frequency converter and no printed RF coil. The gate looks for them in the part name, the manufacturer, the part number and the notes of every line.

A small steel or ferrite body in the head is allowed up to the limit. Its line states the volume in its notes, as `magnetic volume 4.2 mm3`.

The check reads words. It finds a part that is named for what it is; it cannot know that a part with a neutral name has a steel lead. Reading the data sheet stays the designer's work.

## Summaries

After any change to a parts list, write the summaries and commit them with it:

```bash
python -m hwcheck bom --write-summary
```

This writes `bom/<unit>/SUMMARY.md` for every unit that has a parts list: lines, bought and made, totals per currency (currencies are not converted), lines per status, and every unverified line by name. The gate fails when a summary no longer matches its lists.

A summary is generated, so it is never merged by hand. When two packages have changed lists of one unit, run the command once more after the merge and commit what it writes.

There is no total over the units yet. Different packages write the lists of different units, and two packages must not write one file; `hw-release` writes the roll-up once, at the end.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../docs/VERIFICATION.md).
