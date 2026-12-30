# pcb/_lib/models: device cards of the circuit simulator

Owner package: `hw-gate` (the folder and its rule); each card belongs to the package that adds it.

A testbench that needs more than ideal parts takes its device cards (`.model`, `.subckt`) from here. There is none yet: the fixture testbench uses resistors, capacitors and a source only.

## A card

One file per device, `<device>.lib`, UTF-8. Its first lines are comments that say where it comes from; the case `pcb::models` fails a card without them:

```
* JFET of the input stage, pair matched in one package
* source: <maker>, SPICE model <file name>, from <address>
* evidence: maker's model
* read: 2026-12-30
* licence: <what the maker allows; "not redistributable: card written from the data sheet" otherwise>
.model ...
```

| Line | Holds |
|---|---|
| `* source:` | the document or file the numbers come from, with its address or page |
| `* evidence:` | `maker's model`, `data sheet` (a card written from typical values of the data sheet) or `estimate` (with the reasoning in further comment lines) |
| `* read:` | the day the source was read, `YYYY-MM-DD` |

Never enter a parameter that you did not read somewhere: write an `estimate` and say so. A maker's model that may not be redistributed is not committed; write the card from the data sheet and mark it `data sheet`.

A schematic names a card in the simulation fields of its symbol (`sim={"Device": ..., "Library": "<path from the project to this folder>/<device>.lib", "Name": ...}` in `pcblib.writer.Circuit.part`).

No card has been compared with a measured part: nothing has been built.
