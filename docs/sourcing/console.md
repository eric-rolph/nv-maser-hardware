# Sourcing: the console

Owner package: `hw-base-unit`. Line: `bom/base-unit/console.csv`, IZD0021. Nothing has been ordered.

**The board was reported out of stock at its maker on 2026-12-28 (system memo of the design basis, 885.00 USD). Dealers list it in stock, in search results of 2026-12-29.** No page of a dealer could be opened today, so every line of this table is UNVERIFIED.

| Where | Price | Stock as the search result shows it |
|---|---|---|
| maker, redpitaya.com | 885.00 USD (memo) | out of stock on 2026-12-28; the page refused to open on 2026-12-29 |
| DigiKey, site for the Netherlands | 947.72 EUR | 54; maker's lead time 8 weeks |
| Farnell, site for Ireland | 739.09 EUR without VAT | 15 |
| Richardson RFPD | 684.25 USD | 0 |

## What to ask before ordering

- The order number IZD0021: SDRlab 122-16, standard kit, on-board clock. IZD0032 is the version for an external clock.
- The hardware version of the board (V1R1 or later). The pinned logic image was made for the 122-16.
- Of the maker: the part numbers and the switching frequencies of the converters on the board (change request `CR-hw-base-unit-01`).

## If it cannot be had

MaRCoS names the 122-16 as its platform. For the STEMlab 125-14 its description says "partially works". That board has 14-bit converters, so it does not meet REQ-RCV-008 (16 bits). **No other board with 16 bits that MaRCoS supports was found.** The software names no support for the second generation of these boards. The 125-14 can serve to bring up the software and the gradient amplifier while the 122-16 is on order; an image is not made with it.
