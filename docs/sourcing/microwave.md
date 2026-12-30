# Sourcing: modules of the microwave chain

Owner package: `hw-maser-detect`. Lines: `bom/maser-module/microwave.csv`. All pages were read on 2026-12-29. Nothing has been ordered. The addresses are in the notes of each line.

| Part | Price | The page showed | Left open |
|---|---:|---|---|
| Windfreak SynthHD v2 | $2,199.00 | ships from 2027-01-06; 10 MHz to 15 GHz, two channels, up to +20 dBm, reference 10 to 100 MHz, external modulation up to 10 kHz | range of the modulation input; phase noise |
| DiTom D3C8012 | $625.00 | in stock; 8.00 to 12.40 GHz | loss 0.4 dB and isolation 20 dB come from a search summary |
| DiTom D3I8012, two | $625.00 | in stock; 8.00 to 12.40 GHz | loss 0.5 dB, isolation 20 dB and VSWR 1.25 come from a search summary |
| Mini-Circuits ZX60-06183LN+ | $358.55 | none; more by 2027-01-11 | noise figure: revision D of the data sheet 2.8 dB, revision A about 2.0 dB (search summary); 2.8 dB is used |
| Mini-Circuits ZX05-153LH-S+, two | $78.42 | **none, no date** | see below |
| Mini-Circuits ZUDC20-06183-S+ | $408.30 | more than 100 | through loss is an estimate |
| Mini-Circuits MTS-18XL-B+, two | $566.43 | **none, no date** | see below |
| Mini-Circuits ZX10-2-183-S+ | $139.45 | **none, no date** | loss is an estimate |
| Mini-Circuits ZFL-500LN+, BLP-5+, ZFBT-4R2GW+, BW-S20W2+, 086-12SM+ | $116.81, $48.05, $111.57, $45.88, $20.55 | in stock | - |
| Mini-Circuits BW-S3W2+, BW-S10W2+, ANNE-50+ | $45.88, $45.88, $14.84 | none, no date | ordinary parts, many makers |
| Red Pitaya SDRlab 122-16 | $885.00 | out of stock at the maker; its page lists distributors with stock | the version for an external clock ($968.00) was out of stock too |

The circulator, whose price and stock the twin's memo could not verify, is verified now.

**What a replacement must do**, for the three parts without a date:

- Mixer: signal and oscillator ports at 9.8 GHz, third port from direct current to 5 MHz or more (the carrier null needs direct current), oscillator +10 dBm or less, conversion loss 8 dB or less.
- Transfer relay: 50 ohm, SMA; K1 0.1 dB or less and 60 dB or more at 2 to 3 MHz (REQ-MSR-006); K2 0.5 dB or less at 9.8 GHz.
- Splitter: two ways at 9.8 GHz, loss 5 dB or less in all.

Distributor pages (Digi-Key) answered with a bot check and were not used.
