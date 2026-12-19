# Signal Chain & Up-Conversion Readout PCB — Design (Phase 3/5)

Implements the `nv_maser.physics.up_conversion` and `signal_chain` frequency plan:

```
  RX_IN (~1.92–2.13 MHz NMR)
     --> [ U1: ADE-25MH+ Up-Conversion Mixer ] <-- LO (1.4680 GHz from U2 ADF4351 PLL)
     --> [ FL1: 1.47 GHz Cavity Preselector BPF ]
     --> [ CR1: 3-Port Ferrite Circulator -> NV Maser Reflection Cavity ]
     --> [ U3: TQP3M9037 Post-Maser LNA (+22 dB) ]
     --> [ U4: Down-Conversion Mixer -> Baseband DC-50 kHz ]
     --> [ U5: ADS8860 16-bit 1 MSPS ADC ] --> USB-C / Tablet
```

All RF paths use `50 Ω` controlled-impedance microstrip and SMA connectors,
keeping the maser cavity protected by an output isolator (`CR2`) per
`nv-maser-emsec/hardware/nv-maser-frontend/DESIGN.md`.
