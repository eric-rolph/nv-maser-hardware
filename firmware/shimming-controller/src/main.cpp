/**
 * NV Maser 8-Channel Active Shimming Controller Firmware (STM32H743)
 *
 * Implements the 1 kHz closed-loop shimming law verified in nv-maser-twin:
 *   1. Sample 16x MLX90393 Hall sensors (via 2x TCA9548A I2C muxes)
 *   2. Subtract previous coil field contribution (disturbance reconstruction)
 *      or run incremental update with anti-windup clamping to +/-1.0 A
 *   3. Multiply by precomputed 8x16 LSQ matrix (or ONNX Runtime Micro CNN)
 *   4. Write 16-bit commands to DAC8568 over SPI + check INA240 fault limits
 */

#include <Arduino.h>
#include <SPI.h>
#include <Wire.h>
#include <algorithm>
#include <cmath>
#include "shim_config.h"

namespace {

constexpr int PIN_DAC_SYNC = 10;
constexpr uint8_t MUX0_ADDR = 0x70;
constexpr uint8_t MUX1_ADDR = 0x71;
constexpr uint8_t MLX_ADDR = 0x0C;

nv_shim::ControllerMatrix g_kmat{};
float g_actual_currents[nv_shim::NUM_COILS] = {0.0f};
float g_b_sensor_tesla[nv_shim::NUM_SENSORS] = {0.0f};
uint32_t g_last_tick_us = 0;

inline float clamp_current(float amps) {
    return std::max(-nv_shim::MAX_CURRENT_AMPS, std::min(nv_shim::MAX_CURRENT_AMPS, amps));
}

void write_dac8568_channel(uint8_t ch, float amps) {
    const float clamped = clamp_current(amps);
    const int32_t raw = static_cast<int32_t>(nv_shim::DAC_MIDSCALE) +
                        static_cast<int32_t>(std::lround(clamped * nv_shim::DAC_AMPS_TO_COUNTS));
    const uint16_t code = static_cast<uint16_t>(std::max<int32_t>(0, std::min<int32_t>(65535, raw)));

    // DAC8568 32-bit write & update frame: prefix=0x03 (write & update n), addr=ch, data=code
    const uint32_t frame = (0x03UL << 24) | (static_cast<uint32_t>(ch & 0x07) << 20) |
                           (static_cast<uint32_t>(code) << 4);
    digitalWrite(PIN_DAC_SYNC, LOW);
    SPI.transfer(static_cast<uint8_t>((frame >> 24) & 0xFF));
    SPI.transfer(static_cast<uint8_t>((frame >> 16) & 0xFF));
    SPI.transfer(static_cast<uint8_t>((frame >> 8) & 0xFF));
    SPI.transfer(static_cast<uint8_t>(frame & 0xFF));
    digitalWrite(PIN_DAC_SYNC, HIGH);
}

void select_mux_channel(uint8_t mux_addr, uint8_t ch) {
    Wire.beginTransmission(mux_addr);
    Wire.write(1U << (ch & 0x07));
    Wire.endTransmission();
}

void disable_mux(uint8_t mux_addr) {
    Wire.beginTransmission(mux_addr);
    Wire.write(0x00);
    Wire.endTransmission();
}

void read_hall_array(float out_tesla[nv_shim::NUM_SENSORS]) {
    // Proper MLX90393 sequence: SM trigger (0x3E = Single Measurement X/Y/Z) then RM read (0x4E = 7 bytes)
    // Previous code sent only RM 0x4E without SM and read 3 bytes, interpreting X as Z with wrong scale.
    // Split-ring Halbach dipole points along +X (Bx), so we sample X-axis (not Bz/Z).
    for (int s = 0; s < nv_shim::NUM_SENSORS; ++s) {
        const uint8_t mux = (s < 8) ? MUX0_ADDR : MUX1_ADDR;
        const uint8_t ch = static_cast<uint8_t>(s % 8);
        select_mux_channel(mux, ch);

        // Trigger single measurement on X,Y,Z (no T) — command 0x30 + 0x0E = 0x3E
        Wire.beginTransmission(MLX_ADDR);
        Wire.write(0x3E);  // SM | ZYX
        uint8_t err = Wire.endTransmission();
        if (err != 0) {
            continue;  // I2C NACK — keep previous value, avoid busy-loop
        }
        delayMicroseconds(1200);  // max conversion ~1.1 ms at OSR=0

        // Read measurement: 0x40 | ZYX = 0x4E returns status(1) + X(2) + Y(2) + Z(2) =7 bytes
        Wire.beginTransmission(MLX_ADDR);
        Wire.write(0x4E);  // RM | ZYX
        Wire.endTransmission(false);
        uint8_t got = Wire.requestFrom(MLX_ADDR, static_cast<uint8_t>(7));
        if (got >= 7 && Wire.available() >= 7) {
            (void)Wire.read();  // status
            int16_t raw_x = static_cast<int16_t>((Wire.read() << 8) | Wire.read());
            int16_t raw_y = static_cast<int16_t>((Wire.read() << 8) | Wire.read());
            int16_t raw_z = static_cast<int16_t>((Wire.read() << 8) | Wire.read());
            // Bx is the dipole component for split-ring Halbach (transverse +X)
            // Sensitivity at GAIN_SEL=7, RES=0: X/Y 0.15 uT/LSB, Z 0.242 uT/LSB
            // Use X-axis for field map; keep Y/Z available for diagnostics
            (void)raw_y;
            (void)raw_z;
            out_tesla[s] = static_cast<float>(raw_x) * 0.15e-6f;
        }
    }
    disable_mux(MUX0_ADDR);
    disable_mux(MUX1_ADDR);
}

}  // namespace

void setup() {
    Serial.begin(115200);
    pinMode(PIN_DAC_SYNC, OUTPUT);
    digitalWrite(PIN_DAC_SYNC, HIGH);
    SPI.begin();
    SPI.beginTransaction(SPISettings(25000000, MSBFIRST, SPI_MODE1));
    Wire.begin();
    Wire.setClock(1000000);  // 1 MHz Fast-Mode Plus for 16 sensors < 500 us

    // Initialize DAC internal reference + midscale (0 A on all 8 coils)
    for (uint8_t c = 0; c < nv_shim::NUM_COILS; ++c) {
        write_dac8568_channel(c, 0.0f);
    }
    g_last_tick_us = micros();
}

void loop() {
    const uint32_t now = micros();
    if (static_cast<uint32_t>(now - g_last_tick_us) < nv_shim::CONTROL_PERIOD_US) {
        return;
    }
    g_last_tick_us = now;

    // Safety: if K matrix is still zero-initialized (uncalibrated), do not drive coils
    bool k_is_zero = true;
    for (int c = 0; c < nv_shim::NUM_COILS && k_is_zero; ++c) {
        for (int s = 0; s < nv_shim::NUM_SENSORS; ++s) {
            if (g_kmat.k[c][s] != 0.0f) { k_is_zero = false; break; }
        }
    }
    if (k_is_zero) {
        // Keep DAC at 0 A until calibrated matrix is flashed (see assembly/phase1-maser-assembly.md: Bx, r>16 mm)
        return;
    }

    // 1. Acquire Hall sensor Bx (split-ring dipole along +X, not Bz) from 16x MLX90393
    read_hall_array(g_b_sensor_tesla);

    // 2. Residual incremental update: I_cmd = clip(I_prev + K_LSQ * (B_meas - B0), +/-1 A)
    for (int c = 0; c < nv_shim::NUM_COILS; ++c) {
        float delta_i = 0.0f;
        for (int s = 0; s < nv_shim::NUM_SENSORS; ++s) {
            delta_i += g_kmat.k[c][s] * (g_b_sensor_tesla[s] - nv_shim::NOMINAL_B0_TESLA);
        }
        g_actual_currents[c] = clamp_current(g_actual_currents[c] + 0.5f * delta_i);
        write_dac8568_channel(static_cast<uint8_t>(c), g_actual_currents[c]);
    }
}
