#pragma once

#include <SDL3/SDL.h>

#include <cstdint>
#include <vector>

namespace frontend {

// On-screen buttons and a circle pad for phones. Fingers that start on the game's bottom
// screen go to the emulated touch screen instead.
class TouchControls {
public:
    struct Finger {
        SDL_FingerID id;
        float x, y; // window pixels
    };
    struct State {
        uint32_t buttons = 0;
        float stick_x = 0, stick_y = 0; // -1..1, up is positive
        bool swap_screens = false;
        bool touching = false;
        float touch_x = 0, touch_y = 0; // window pixels
    };

    // On its side the phone shows L and R beside the screens and the rest in a strip below them:
    // both in percent of the usable height.
    static constexpr float SIDE = 13, STRIP = 37;

    static bool enabled();
    // The fingers currently on the window.
    static std::vector<Finger> fingers(SDL_Window *window);

    // `area` is the usable part of the window and `bottom` is where the bottom screen is
    // shown, both in window pixels. With `buttons` false only the bottom screen reacts.
    State update(const std::vector<Finger> &fingers, const SDL_FRect &area, const SDL_FRect &bottom, bool buttons);
    void draw(SDL_Renderer *renderer, const SDL_FRect &area) const;

private:
    enum class Owner { Buttons, Stick, Screen };
    struct Tracked {
        SDL_FingerID id;
        Owner owner;
    };
    std::vector<Tracked> tracked;
    State state;
};

} // namespace frontend
