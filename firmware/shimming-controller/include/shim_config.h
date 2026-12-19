#pragma once

#include <cstdint>

namespace nv_shim {

constexpr int NUM_COILS = 8;
constexpr int NUM_SENSORS = 16;  // 4x4 Hall array over 6x6 mm active zone
constexpr float MAX_CURRENT_AMPS = 1.0f;
constexpr float NOMINAL_B0_TESLA = 0.050f;
constexpr uint32_t CONTROL_PERIOD_US = 1000;  // 1 kHz shimming loop

// DAC8568 16-bit bipolar current scaling: [-1.0 A, +1.0 A] -> [0, 65535]
constexpr uint16_t DAC_MIDSCALE = 32768;
constexpr float DAC_AMPS_TO_COUNTS = 32767.0f / MAX_CURRENT_AMPS;

// Precomputed ridge least-squares map (8 coils x 16 Hall sensors, A / Tesla).
// Export exact matrix from nv_maser.physics.halbach_3d + HallSensorArray:
//   I_cmd = clip(K_LSQ * (B_measured - B_coil(I_prev) - B0), -1.0, +1.0)
// Placeholder identity-scaled gradient coefficients until board-specific calibration.
struct ControllerMatrix {
    float k[NUM_COILS][NUM_SENSORS];
};

}  // namespace nv_shim
