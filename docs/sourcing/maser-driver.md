# Sourcing: driver board of the shim and lock coils

Owner package: `hw-maser-driver`. Parts list: [bom/maser-module/driver.csv](../../bom/maser-module/driver.csv). Nothing has been ordered.

## How the prices were read

On 2026-12-29 the product pages of Digi-Key (site for the United Kingdom, prices in pounds without tax) were opened one by one. Each line with the status `verified-page` names its page. Mouser, Farnell, RS and the dollar site of Digi-Key did not answer or refused the request; no price comes from them.

The remaining lines are `unverified`: ordinary chip resistors and capacitors whose part numbers were put together from the makers' codes, the bare board, and the spacers. Any part of the same value, size and tolerance serves for the chips.

## What to watch

| Part | Found on 2026-12-29 | What to do |
|---|---|---|
| OPA2197IDR, 11 pieces | none in stock; 2,500 expected in May 2027 | Look for the tube version OPA2197ID, or take the OPA2192 of the same maker: same pins, lower offset (its data sheet was not opened here: check supply range and output current). Do not take a part without 60 mA of output current on 5 V rails. |
| DAC80508M, 1 piece | the reel version DAC80508MRTER has none in stock; DAC80508MRTET has 426 | Order the MRTET. **The letter M matters**: the version Z wakes at zero, which is full negative current. The version MC has a clear input in place of the data output and needs a change of the board. |
| DAC80501M, 1 piece | 1,899 in stock | The letter M matters here too. |
| CD74HCT4053M96, 3 pieces | 2,497 in stock, listed as active | The data sheet of January 2026 marks this order code as not for new designs. The Nexperia 74HCT4053D has the same pins; its data sheet could not be opened: UNVERIFIED. |
| Thin-film resistors of 10 and 20 kohm, 0.1 % | none in stock, deliveries due around the turn of the year | Any 0603 part of 0.1 % and 25 ppm/K. |
| Sense resistors, 1 % | in stock | No 0.5 % part of 1 ohm in 2512 was found; the channel is calibrated instead ([DESIGN.md](../../pcb/maser-driver/DESIGN.md)). |
| NUCLEO-H753ZI | 427 in stock, active | Lead time 99 weeks once the stock is gone: buy two. |
| Sockets SSQ-135-01-T-D, 2 pieces | 3 in stock, 257 at the maker | - |

## The bare board

Fabrication set: [pcb/maser-driver/fab](../../pcb/maser-driver/fab). To be asked of a board house, with the template of this folder; no quotation has been asked for:

- 175 x 172 mm, T-shaped outline with eight round holes, 2 layers, 1.6 mm FR-4 with a glass transition of 150 degC or more;
- **70 um (2 oz) copper on both sides**; track 0.25 mm, gap 0.2 mm, drill 0.3 mm at the least;
- solder mask on both sides, legend on the front, lead-free finish;
- electrical test of every net against the Gerber files.

All parts stand on the front except J1 and J2, which are soldered on the underside. The converter U1 (WQFN-16, 0.5 mm) needs a stencil and hot air or an oven; everything else can be soldered by hand.

## Supplies

Two RS-15-5 give +5 V and -5 V, each up to 3 A. The board draws 2.9 A from one rail when every channel stands at its limit with the same sign, the processor board included. Set both to 5.0 V before they are connected.
