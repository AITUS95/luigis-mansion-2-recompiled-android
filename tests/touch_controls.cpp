#include "touch_controls.h"

#include "frontend/frontend.h"

#include <cmath>
#include <cstdio>

using namespace frontend;

#define CHECK(condition) \
    if (!(condition)) { std::fprintf(stderr, "failed: %s (line %d)\n", #condition, __LINE__); return 1; }

int main() {
    // A 3088x1440 phone in landscape, with the bottom screen as a small map at the top right.
    const SDL_FRect area{0, 0, 3088, 1440}, bottom{2100, 40, 576, 432};
    TouchControls touch;
    const float u = 14.4f;
    const TouchControls::Finger a{1, 3088 - 8 * u, 72 * u}, stick{2, 21 * u + 14 * u, 74 * u}, map{3, 2300, 200};

    auto s = touch.update({a, stick, map}, area, bottom, true);
    CHECK(s.buttons == BTN_A);
    CHECK(std::abs(s.stick_x - 1) < 0.01f && std::abs(s.stick_y) < 0.01f);
    CHECK(s.touching && s.touch_x == 2300 && s.touch_y == 200);

    // The stick keeps its finger when it slides away, and up is positive.
    s = touch.update({{2, 21 * u, 10 * u}}, area, bottom, true);
    CHECK(s.buttons == 0 && !s.touching && std::abs(s.stick_y - 1) < 0.01f);

    // A finger on the map stays on it, clamped to its edge.
    touch.update({}, area, bottom, true);
    touch.update({map}, area, bottom, true);
    s = touch.update({{3, 3000, 1000}}, area, bottom, true);
    CHECK(s.buttons == 0 && s.touch_x == 2675 && s.touch_y == 471);

    // Sliding between buttons presses the one under the finger.
    touch.update({}, area, bottom, true);
    touch.update({a}, area, bottom, true);
    s = touch.update({{1, 3088 - 19 * u, 84 * u}}, area, bottom, true);
    CHECK(s.buttons == BTN_B);

    // With a controller connected only the bottom screen reacts.
    touch.update({}, area, bottom, false);
    s = touch.update({a, stick, map}, area, bottom, false);
    CHECK(s.buttons == 0 && s.stick_x == 0 && s.touching);
    std::puts("Touch controls passed");
}
