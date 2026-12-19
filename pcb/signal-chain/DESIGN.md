# Signal Chain & Parametric Up-Conversion Readout PCB — Design (Phase 3/5)

Implements the **Manley-Rowe Varactor Parametric Up-Converter** (`nv_maser.physics.up_conversion.ParametricUpConverterSpec`) feeding the 1.47 GHz NV Maser, eliminating the `-6.5 dB` (`1,862 K`) passive double-balanced mixer penalty discovered in digital-twin SNR validation:

```
  RX_IN (~1.92–2.13 MHz NMR, 77 K / 200 K / 300 K surface coil)
     --> [ D1: MA46H200 GaAs Varactor Parametric Up-Converter ] <-- LO Pump (1.4680 GHz from U2 ADF4351 + PA)
         (Manley-Rowe USB Gain G_MR <= 28.3 dB, T_var ~ 19 K @ 300 K / ~5 K @ 77 K)
     --> [ FL1: 1.47 GHz Cavity Preselector BPF ]
     --> [ CR1: 3-Port Ferrite Circulator -> NV Maser Reflection Cavity ]
     --> [ U3: TQP3M9037 Post-Maser LNA (+22 dB) ]
     --> [ U4: ADE-25MH+ Down-Conversion Mixer -> Baseband DC-50 kHz ]
     --> [ U5: ADS8860 16-bit 1 MSPS ADC ] --> USB-C / Tablet
```

All RF paths use `50 Ω` controlled-impedance microstrip and SMA connectors,
keeping the maser cavity protected by an output isolator per
`nv-maser-emsec/hardware/receiver-frontend/DESIGN.md`.
