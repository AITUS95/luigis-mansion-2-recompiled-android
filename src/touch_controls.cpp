#include "touch_controls.h"

#include "frontend/frontend.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <span>

namespace frontend {
namespace {
constexpr uint32_t SWAP = 1u << 31; // not a HID button

struct TouchButton {
    uint32_t bit;
    const char *label;
    float x, y, radius; // percent of the area's height; negative x counts from the right edge
    bool centered = false; // x is relative to the middle
};
constexpr TouchButton BUTTONS[] = {
    {BTN_A, "A", -8, 72, 6.5f},
    {BTN_B, "B", -19, 84, 6.5f},
    {BTN_X, "X", -19, 60, 6.5f},
    {BTN_Y, "Y", -30, 72, 6.5f},
    {BTN_L, "L", 10, 44, 7},
    {BTN_R, "R", -8, 47, 7},
    {BTN_UP, "^", 12, 8, 4.5f},
    {BTN_DOWN, "v", 12, 26, 4.5f},
    {BTN_LEFT, "<", 5, 17, 4.5f},
    {BTN_RIGHT, ">", 19, 17, 4.5f},
    {BTN_SELECT, "SEL", -9, 95, 4.5f, true},
    {BTN_START, "STA", 9, 95, 4.5f, true},
    {SWAP, "<>", 0, 95, 4.5f, true},
};
constexpr float STICK_X = 21, STICK_Y = 74, STICK_RADIUS = 14;

// An upright phone has both screens above these: percent of the area's width, y up from its lower
// edge. Both screens are always shown, so there is nothing to swap.
constexpr TouchButton UPRIGHT[] = {
    {BTN_A, "A", -9, -29, 6.5f},
    {BTN_B, "B", -20, -18, 6.5f},
    {BTN_X, "X", -20, -40, 6.5f},
    {BTN_Y, "Y", -31, -29, 6.5f},
    {BTN_L, "L", 10, -61, 7},
    {BTN_R, "R", -10, -61, 7},
    {BTN_UP, "^", 38, -69, 4.5f},
    {BTN_DOWN, "v", 38, -53, 4.5f},
    {BTN_LEFT, "<", 30, -61, 4.5f},
    {BTN_RIGHT, ">", 46, -61, 4.5f},
    {BTN_SELECT, "SEL", -7, -6, 4.5f, true},
    {BTN_START, "STA", 7, -6, 4.5f, true},
};
constexpr float UPRIGHT_STICK_X = 21, UPRIGHT_STICK_Y = -29;

bool upright(const SDL_FRect &area) { return area.h > area.w; }
float unit_of(const SDL_FRect &area) { return (upright(area) ? area.w : area.h) / 100; }
std::span<const TouchButton> buttons_for(const SDL_FRect &area) {
    if (upright(area)) return UPRIGHT;
    return BUTTONS;
}
SDL_FPoint stick_center(const SDL_FRect &area) {
    const float unit = unit_of(area);
    if (upright(area)) return {area.x + UPRIGHT_STICK_X * unit, area.y + area.h + UPRIGHT_STICK_Y * unit};
    return {area.x + STICK_X * unit, area.y + STICK_Y * unit};
}

SDL_FPoint place(const TouchButton &b, const SDL_FRect &area) {
    const float unit = unit_of(area);
    const float x = b.centered ? area.x + area.w / 2 + b.x * unit
                    : b.x < 0  ? area.x + area.w + b.x * unit
                               : area.x + b.x * unit;
    return {x, area.y + (b.y < 0 ? area.h : 0) + b.y * unit};
}

float distance(float ax, float ay, float bx, float by) { return std::hypot(ax - bx, ay - by); }

uint32_t button_at(float x, float y, const SDL_FRect &area) {
    const TouchButton *best = nullptr;
    float nearest = 1.2f; // a little larger than drawn
    for (const TouchButton &b : buttons_for(area)) {
        const SDL_FPoint p = place(b, area);
        const float d = distance(x, y, p.x, p.y) / (b.radius * unit_of(area));
        if (d < nearest) nearest = d, best = &b;
    }
    return best ? best->bit : 0;
}

void draw_disc(SDL_Renderer *renderer, float x, float y, float radius, SDL_FColor color) {
    constexpr int SEGMENTS = 32;
    std::array<SDL_Vertex, SEGMENTS + 1> vertices{};
    std::array<int, SEGMENTS * 3> indices;
    vertices[0] = {{x, y}, color, {}};
    for (int i = 0; i < SEGMENTS; ++i) {
        const float angle = float(i) * 2 * SDL_PI_F / SEGMENTS;
        vertices[i + 1] = {{x + radius * std::cos(angle), y + radius * std::sin(angle)}, color, {}};
        indices[i * 3] = 0;
        indices[i * 3 + 1] = i + 1;
        indices[i * 3 + 2] = (i + 1) % SEGMENTS + 1;
    }
    SDL_RenderGeometry(renderer, nullptr, vertices.data(), int(vertices.size()), indices.data(), int(indices.size()));
}
} // namespace

bool TouchControls::enabled() {
    static const bool on = [] {
        if (const char *value = std::getenv("LGM2_TOUCH_CONTROLS")) return std::atoi(value) != 0;
#ifdef __ANDROID__
        return true;
#else
        return false;
#endif
    }();
    return on;
}

std::vector<TouchControls::Finger> TouchControls::fingers(SDL_Window *window) {
    std::vector<Finger> found;
    int width = 0, height = 0, devices = 0;
    SDL_GetWindowSizeInPixels(window, &width, &height);
    SDL_TouchID *ids = SDL_GetTouchDevices(&devices);
    for (int i = 0; ids && i < devices; ++i) {
        if (SDL_GetTouchDeviceType(ids[i]) != SDL_TOUCH_DEVICE_DIRECT) continue;
        int count = 0;
        SDL_Finger **list = SDL_GetTouchFingers(ids[i], &count);
        for (int j = 0; list && j < count; ++j)
            found.push_back({list[j]->id, list[j]->x * float(width), list[j]->y * float(height)});
        SDL_free(list);
    }
    SDL_free(ids);
    return found;
}

TouchControls::State TouchControls::update(const std::vector<Finger> &fingers, const SDL_FRect &area,
                                           const SDL_FRect &bottom, bool buttons) {
    std::erase_if(tracked, [&](const Tracked &t) {
        return std::none_of(fingers.begin(), fingers.end(), [&](const Finger &f) { return f.id == t.id; });
    });
    state = {};
    const auto [cx, cy] = stick_center(area);
    const float radius = STICK_RADIUS * unit_of(area);
    for (const Finger &f : fingers) {
        auto known = std::find_if(tracked.begin(), tracked.end(), [&](const Tracked &t) { return t.id == f.id; });
        if (known == tracked.end()) {
            Owner owner = Owner::Buttons;
            const SDL_FPoint point{f.x, f.y};
            const bool on_button = buttons && button_at(f.x, f.y, area);
            if (!on_button && SDL_PointInRectFloat(&point, &bottom)) {
                owner = Owner::Screen;
            } else if (buttons && !on_button && distance(f.x, f.y, cx, cy) < radius * 1.5f &&
                       std::none_of(tracked.begin(), tracked.end(),
                                    [](const Tracked &t) { return t.owner == Owner::Stick; })) {
                owner = Owner::Stick;
            }
            tracked.push_back({f.id, owner});
            known = tracked.end() - 1;
        }
        switch (known->owner) {
        case Owner::Screen:
            state.touching = true;
            state.touch_x = std::clamp(f.x, bottom.x, bottom.x + bottom.w - 1);
            state.touch_y = std::clamp(f.y, bottom.y, bottom.y + bottom.h - 1);
            break;
        case Owner::Stick: {
            if (!buttons) break;
            float x = (f.x - cx) / radius, y = (cy - f.y) / radius;
            const float length = std::hypot(x, y);
            if (length > 1) x /= length, y /= length;
            if (length > 0.15f) state.stick_x = x, state.stick_y = y;
            break;
        }
        case Owner::Buttons:
            if (buttons) state.buttons |= button_at(f.x, f.y, area);
            break;
        }
    }
    state.swap_screens = state.buttons & SWAP;
    state.buttons &= ~SWAP;
    return state;
}

void TouchControls::draw(SDL_Renderer *renderer, const SDL_FRect &area) const {
    const float unit = unit_of(area);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    const auto [cx, cy] = stick_center(area);
    draw_disc(renderer, cx, cy, STICK_RADIUS * unit, {1, 1, 1, 0.14f});
    draw_disc(renderer, cx + state.stick_x * STICK_RADIUS * unit, cy - state.stick_y * STICK_RADIUS * unit,
              6 * unit, {1, 1, 1, 0.35f});
    float old_x = 1, old_y = 1;
    SDL_GetRenderScale(renderer, &old_x, &old_y);
    for (const TouchButton &b : buttons_for(area)) {
        const SDL_FPoint p = place(b, area);
        const bool down = b.bit == SWAP ? state.swap_screens : (state.buttons & b.bit) != 0;
        draw_disc(renderer, p.x, p.y, b.radius * unit, {1, 1, 1, down ? 0.55f : 0.2f});
        const float scale = std::max(1.0f, unit * (std::strlen(b.label) > 1 ? 0.3f : 0.5f));
        const float size = SDL_DEBUG_TEXT_FONT_CHARACTER_SIZE * scale;
        SDL_SetRenderScale(renderer, scale, scale);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 220);
        SDL_RenderDebugText(renderer, (p.x - size * float(std::strlen(b.label)) / 2) / scale, (p.y - size / 2) / scale,
                            b.label);
        SDL_SetRenderScale(renderer, old_x, old_y);
    }
}

} // namespace frontend
