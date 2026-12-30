# Sourcing: the gradient amplifier

Owner package: `hw-base-unit`. Lines: `bom/base-unit/gradient-amp.csv`. Nothing has been ordered.

**No assembled amplifier was found; the base unit builds the open GPA-FHDO.** The board is ordered from the Gerber set of version 1.2 in the pinned commit (four layers, 130 x 200 mm, 2 mm thick, 12 Gerber files and one drill file, checked by `pcb/gradient-amp/check_upstream.py`) and assembled with the changes in [pcb/gradient-amp/README.md](../../pcb/gradient-amp/README.md).

## What was opened on 2026-12-29

| Page | What it says |
|---|---|
| repository and file list of the pinned commit | last commit 2023-08-09; Gerber, drill, assembly list, KiCad schematic and layout, parts list with 23 lines; licences CERN OHL 1.2 and GPL 3 |
| ti.com, product page OPA549 | status ACTIVE; 8 A continuous, 10 A peak; packages with 11 pins |
| ti.com, store page OPA549T | out of stock |
| ti.com, data sheet SBOS093E | the values of the model card |
| electronicsdatasheets.com | ADS8684IDBTR: 1112 at Mouser, 12.14 USD. OPA549S (surface-mount tab, another shape): several dealers |

A search result shows OPA549T at DigiKey and Mouser from 23.66 to 34.44 USD, without a stock figure.

## The output device

The memo of the design basis had left the output device unverified. It is the **OPA549T**, two per channel, in production. If it cannot be had in time:

- **OPA549S** is the same chip in a package whose leads are formed for surface mounting; its leads can be bent to the holes of the board. The electrical values are the same by the data sheet. Check the tab against the heat sink.
- Any other device needs the measurement that qualifies it: a step of 0 to 8 A into 1.7 ohm and 14 uH at 26.5 V, 8 A reached within 30 us with less than 25 % overshoot, and a current of at most 10 A with the command at full scale into 0.5 ohm.

## What a request for the board must state

Outline 130 x 200 mm; four layers; 2 mm; copper weight, which the published set does not state: ask 70 um outside and 35 um inside (the coil tracks carry 8 A for 300 us and 1 A r.m.s. at most); finish free of tin whiskers, ENIG; electrical test; five boards.
