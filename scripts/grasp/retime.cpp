// Offline Ruckig calculation. A shared scalar phase preserves the geometric line.
// The output contains timing statistics only; there is no actuator connection.
#include <ruckig/ruckig.hpp>
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <stdexcept>

int main() {
    using namespace ruckig;
    double displacement, speed, acceleration, jerk;
    if (!(std::cin >> displacement >> speed >> acceleration >> jerk)
        || !(displacement > 0 && speed > 0 && acceleration > 0 && jerk > 0))
        return 2;
    Ruckig<1> otg;
    InputParameter<1> input;
    Trajectory<1> trajectory;
    input.current_position = input.current_velocity = input.current_acceleration = {0.0};
    input.target_position = {displacement};
    input.target_velocity = input.target_acceleration = {0.0};
    input.max_velocity = {speed};
    input.max_acceleration = {acceleration};
    input.max_jerk = {jerk};
    if (otg.calculate(input, trajectory) < 0) return 3;
    const double duration = trajectory.get_duration();
    if (!std::isfinite(duration) || duration <= 0) return 4;
    double prev = 0, vmax = 0, amax = 0;
    std::array<double,1> x, v, a;
    for (int i = 0; i <= 500; ++i) {
        trajectory.at_time(duration * i / 500, x, v, a);
        if (x[0] < prev - 1e-10 || x[0] > displacement + 1e-10) return 5;
        prev = x[0];
        vmax = std::max(vmax, std::abs(v[0]));
        amax = std::max(amax, std::abs(a[0]));
    }
    if (std::abs(prev-displacement) > 1e-9 || std::abs(v[0])+std::abs(a[0]) > 1e-9)
        return 6;
    std::cout << "{\"duration_s\":" << duration << ",\"peak_rad_s\":" << vmax
              << ",\"peak_rad_s2\":" << amax << "}\n";
}
