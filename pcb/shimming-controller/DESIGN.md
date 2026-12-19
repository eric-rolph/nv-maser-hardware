# 8-Channel Active Shimming Controller & 4×4 Hall Array — Design

Hardware implementation of the `nv-maser-twin` closed-loop shimming subsystem
(`FeedbackConfig` + `CoilConfig`), matched to `bom/electronics/shimming_controller_bom.csv`.

## Architecture

```
                     +--- 16x MLX90393 Hall Array (4x4 over active zone) ---+
                     |            (via 2x TCA9548A I2C muxes, 1 kHz)        |
                     v                                                      |
  USB-C / UART ---> [ U1: STM32H743 MCU ] ---> SPI ---> [ U2: DAC8568 ]     |
                     (LSQ / ONNX CNN, <1 ms)             (16-bit, 8 ch)     |
                                                               |            |
                                                 8x [OPA4188 + OPA548 + INA240]
                                                               |            |
                                                 +/-1 A bipolar to J2 (8-ch shim flex)
```

## Key Specs (Matched to `nv-maser-twin` `config/default.yaml`)

| Parameter | Value | Twin Config Mapping |
|---|---|---|
| Shim channels | 8 independent bipolar | `coils.num_coils = 8` |
| Max current / ch | `±1.0 A` (`OPA548` + `0.1 Ω` Kelvin shunt) | `coils.max_current_amps = 1.0` |
| DAC resolution | 16-bit (`30.5 µA/LSB`) | `feedback.dac_bits = 16` |
| Hall sensor grid | 16 sensors (`4×4` across `±2.4 mm` active zone) | `feedback.num_sensors = 16`, `use_sensor_feedback = true` |
| Loop period | `1000 µs` (`1 kHz`) | `feedback.control_loop_period_us = 1000.0` |
| Inference budget | `< 500 µs` (`< 1 ms`) on Cortex-M7 @ 480 MHz | `feedback.computation_latency_us = 100.0` |
| Target coil load | `R ≈ 5 Ω`, `L ≈ 100 µH` (`τ ≈ 20 µs`) | `feedback.coil_resistance_ohm`, `coil_inductance_uh` |

## Net List (Logical)

| Net | From | To |
|---|---|---|
| `SPI_SCK`, `SPI_MOSI`, `SPI_CS_DAC` | `U1` (STM32H743) | `U2` (DAC8568) |
| `I2C_SDA`, `I2C_SCL` | `U1` (STM32H743) | `U3`, `U4` (TCA9548A muxes → `4×4` Hall array) |
| `VOUT0..VOUT7` | `U2` (DAC8568) | `A0..A7` (8× `OPA548` current-control stages) |
| `COIL0_P..COIL7_P`, `COIL_RET` | `A0..A7` via `0.1 Ω` shunts | `J2` (8-ch shim coil flex header) |
| `ISENSE0..ISENSE7` | `INA240` current sense amps | `U1` ADC pins (inner current-loop telemetry) |
| `+12V`, `-12V`, `+5V_ANA`, `+3V3`, `GND` | Power entry `J1` + LDOs | Drivers / DAC / MCU & sensors |

## Layout Rules

- **Star-ground separation** between high-current `±12 V` coil return (`PGND`) and low-noise
  `+5V_ANA` / `DAC8568` / `INA240` analog reference (`AGND`), joined at a single bridge beneath `U2`.
- Keep `0.1 Ω` Kelvin shunts (`WSL2512`) within `5 mm` of `INA240` differential inputs.
- Keep all connectors and components **non-magnetic** near the Halbach bore; locate the
  controller PCB `≥ 80 mm` from the diamond cavity, connected via twisted-pair flex (`J2`) and
  shielded FFC (`J3`) to the `4×4` Hall sensor carrier.
