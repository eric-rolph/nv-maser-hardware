# bom: parts lists, one folder per unit

Owner packages: by folder, see the table.

A parts list here has to end in something a builder can order. The rules for that are data, in [RULES.yaml](RULES.yaml), and the gate applies them to every line. **Nothing on any list has been ordered or received**, and nothing has been built.

| Folder or file | Owner package | Holds |
|---|---|---|
| [head/](head/README.md) | `hw-head-mech`, `hw-head-electronics`, by file | parts of the head |
| [base-unit/](base-unit/README.md) | `hw-base-unit`, `hw-base-safety`, by file | parts of the base unit |
| [maser-module/](maser-module/README.md) | `hw-maser-module`, `hw-maser-magnet`, `hw-base-safety`, `hw-maser-driver`, `hw-maser-detect`, by file | parts of the maser research module |
| [test-equipment/](test-equipment/README.md) | `hw-maser-detect`, `hw-procedures-head`, `hw-procedures-maser`, by file | instruments and consumables of the bench procedures |
| `RULES.yaml`, `README.md` | `hw-foundation`, then `hw-gate` | the rules and this page |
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
| `Unit Price` | price of one, a plain number | a number, not negative; above zero on a bought line, unless the line is `unverified` |
| `Currency` | ISO 4217 code of the price | one of the list in `RULES.yaml` |
| `Price Date` | the day the price was read or quoted, `YYYY-MM-DD` | a date, not later than today |
| `Status` | what is known about part number and price | `verified-page`, `quotation` or `unverified` |
| `Notes` | anything else; with `quotation`, the name of the quotation and its request file; with `verified-page`, the address of the page and the lead time | with `quotation`: a file `docs/sourcing/<name>.md` that exists and is filled in; with `verified-page`: an address (`https://...`) and `lead time in stock` or `lead time 3 weeks` |

So a bought line is orderable when it has four things: a manufacturer part number, a vendor, a dated price and a status. A line that lacks one fails the gate.

## The status of a line

| Status | Means |
|---|---|
| `verified-page` | The vendor's page for this part number was opened on the price date and showed this price. The notes give the address of the page, so that anybody can read the price again, and the lead time the page showed that day. Not possible for a part made to a drawing. |
| `quotation` | The price comes from a written quotation, which the notes name together with the request it answers: a copy of [the template](../docs/sourcing/TEMPLATE_request_for_quotation.md) under `docs/sourcing/`, with the specification, the quantity, the acceptance test and the delivery that were asked for. |
| `unverified` | Nobody has checked the part number or the price. Only such a line may carry the price 0 for a bought part. |

An `unverified` line is allowed. It is counted and listed by name at the head of the summary of its unit, before any total, so nobody can take the total for more than it is. Do not enter a part number or a price that you did not read somewhere: write what you know and mark the line `unverified`.

## What must not be on a list

`RULES.yaml` lists, per unit, kinds of part that the design basis keeps out, each with the requirement that says so: in the head no laser, no switching converter, no fan, no RG316 cable (nor another type with a steel centre conductor that the rule names) and no steel or ferrite body above the volume limit of REQ-SYS-004; in no unit a Hall sensor; in the imaging path no frequency converter and no printed RF coil. The gate looks for them in the part name, the manufacturer, the part number and the notes of every line.

REQ-SHM-007 allows two uses of a Hall sensor, and neither is a part of a unit: the probe for polarity and gross strength at the assembly of the magnets, and a monitor outside the maser module. Both are listed in [test-equipment/](test-equipment/README.md), where the rule does not apply.

A small steel or ferrite body in the head is allowed up to the limit. Its line states the volume in its notes, as `magnetic volume 4.2 mm3`.

The check reads words. It finds a part that is named for what it is, under the names that the pattern of its rule lists; it cannot know that a part with a neutral name has a steel lead, or that a cable type the rule does not name has a steel centre conductor. Reading the data sheet stays the designer's work. It also reads the notes, so a note that names a forbidden thing ("replaces the steel screw") is found: word the note without it.

## Summaries

After any change to a parts list, write the summaries and commit them with it:

```bash
python -m hwcheck bom --write-summary
```

This writes `bom/<unit>/SUMMARY.md` for every unit that has a parts list: first the count of the unverified lines and every one of them by name, then lines, bought and made, totals per currency (currencies are not converted), lines per status and the dates of the oldest and the newest price. `python -m hwcheck regen --all` writes the summaries too. The gate fails when a summary no longer matches its lists.

A summary is generated, so it is never merged by hand. When two packages have changed lists of one unit, run the command once more after the merge and commit what it writes.

There is no total over the units yet. Different packages write the lists of different units, and two packages must not write one file; `hw-release` writes the roll-up once, at the end.

How the gate finds and checks the files is described in [docs/VERIFICATION.md](../docs/VERIFICATION.md).
