# Shimming Controller Firmware (STM32H743 + DAC8568 + 16× MLX90393)

PlatformIO firmware implementing the `1 kHz` real-time shimming control loop
matched to `pcb/shimming-controller/DESIGN.md` and `nv-maser-twin`:

- Reads the `4×4` `MLX90393` Hall array across dual `TCA9548A` I²C multiplexers
  at `1 MHz` Fast-Mode Plus.
- Evaluates incremental ridge least-squares updates (`I = clip(I + α K (B - B₀))`)
  with anti-windup clamping (`±1.0 A`) matching `ClosedLoopSimulator`.
- Drives all 8 channels of the 16-bit `DAC8568` over `25 MHz` SPI.

## Build

```bash
pio run -d firmware/shimming-controller
```
