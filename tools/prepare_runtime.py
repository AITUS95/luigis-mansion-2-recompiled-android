"""Apply the LM2 frontend changes to the pinned Clockwork runtime."""

import argparse
import shutil
from pathlib import Path


def change(path, replacements):
    source = path.read_text(encoding="utf-8")
    for old, new in replacements:
        if source.count(old) != 1:
            raise ValueError(f"{path}: expected one match for {old[:80]!r}")
        source = source.replace(old, new)
    path.write_text(source, encoding="utf-8")


def span(path, start, end):
    source = path.read_text(encoding="utf-8")
    first = source.index(start)
    return source[first:source.index(end, first)]


def prepare(upstream, output):
    for directory in ("src", "include"):
        shutil.copytree(upstream / "runtime" / directory, output / directory, dirs_exist_ok=True)
    src = output / "src"
    frontend = src / "frontend"
    sdl = frontend / "sdl.cpp"
    change(sdl, [
        ('#include "handoff.h"\n', ""),
        ('#include "launcher.h"\n', ""),
        ('#include "settings.h"\n', '#include "settings.h"\n#include "controls_menu.h"\n#include "touch_controls.h"\n'),
        (span(sdl, "bool hand_off_or_explain", "void run(void (*start)"), ""),
        ("const char *cli_dump, bool force_launcher, bool play", "const char *cli_dump"),
        ("        if (std::string problem; !hand_off_or_explain(cli_dump, &problem)) fatal(\"%s\", problem.c_str());\n", ""),
        ('SDL_SetAppMetadata("Clockwork", nullptr, "io.github.yw2recomp")',
         'SDL_SetAppMetadata("Luigi\'s Mansion 2", nullptr, "local.lgm2.native")'),
        ('"Clockwork - Yo-kai Watch 2"', '"Luigi\'s Mansion 2"'),
        ('"Clockwork: Yo-kai Watch 2 stopped"', '"Luigi\'s Mansion 2"'),
        ("    fatal_hook = show_fatal;", '    if (!std::getenv("LGM2_NO_DIALOG")) fatal_hook = show_fatal;'),
        ("        if (s.gpu_renderer) {", '        if (s.gpu_renderer && !std::getenv("LGM2_CPU_PICA")) {'),
        ("""        if (!renderer && !(renderer = SDL_CreateRenderer(window, nullptr)))
            fatal("cannot create a renderer: %s", SDL_GetError());""",
         """#ifdef _WIN32
        if (!renderer) renderer = SDL_CreateRenderer(window, "direct3d11");
#endif
        if (!renderer) renderer = SDL_CreateRenderer(window, nullptr);
        if (!renderer) fatal("cannot create a renderer: %s", SDL_GetError());"""),
        (span(sdl, "    // the launcher, unless", "    if (device && !pica::gpu::init"),
         '    game_path = s.game_path;\n    const std::string game_id = "lm2";\n'),
        (span(sdl, '        LOG("no window', "    s.load();"), '        fatal("SDL initialization failed: %s", SDL_GetError());\n    }\n'),
        (span(sdl, "constexpr int TRIGGER_THRESHOLD", "uint32_t gamepad_buttons"), """template<typename Pressed>
uint32_t digital_buttons(Pressed pressed, int16_t &cx, int16_t &cy) {
    uint32_t buttons = 0;
    for (int i = C_A; i < C_CIRCLE_UP; ++i)
        if (pressed(i)) buttons |= CONTROLS[i].button;
    const int x = int(pressed(C_CIRCLE_RIGHT)) - int(pressed(C_CIRCLE_LEFT));
    const int y = int(pressed(C_CIRCLE_UP)) - int(pressed(C_CIRCLE_DOWN));
    if (x || y) cx = int16_t(x * CIRCLE_MAX), cy = int16_t(y * CIRCLE_MAX);
    return buttons;
}

"""),
        (span(sdl, "uint32_t gamepad_buttons", "SDL_ScaleMode scale_mode()"), """uint32_t gamepad_buttons(SDL_Gamepad *g, int16_t &cx, int16_t &cy) {
    const Settings &s = settings();
    const auto x_axis = s.swap_sticks ? SDL_GAMEPAD_AXIS_RIGHTX : SDL_GAMEPAD_AXIS_LEFTX;
    const auto y_axis = s.swap_sticks ? SDL_GAMEPAD_AXIS_RIGHTY : SDL_GAMEPAD_AXIS_LEFTY;
    const int ax = SDL_GetGamepadAxis(g, x_axis), ay = SDL_GetGamepadAxis(g, y_axis);
    constexpr int deadzone = 6000;
    if (std::abs(ax) > deadzone || std::abs(ay) > deadzone) {
        cx = int16_t(ax * CIRCLE_MAX / 32767);
        cy = int16_t(-ay * CIRCLE_MAX / 32767);
    }
    return digital_buttons([&](int i) { return pad_pressed(g, s.pad[i]); }, cx, cy);
}

"""),
        ("SDL_ScaleMode scale_mode() {", """struct GamepadTouch {
    float x = 0.5f, y = 0.5f;
    uint64_t last_frame = SDL_GetTicks(), last_active = 0;
    bool visible = false, pressed = false;

    void update(const std::vector<SDL_Gamepad *> &pads, const Layout &layout, Input &in, bool keyboard_touch) {
        const uint64_t now = SDL_GetTicks();
        const float seconds = std::min<uint64_t>(now - last_frame, 50) / 1000.0f;
        last_frame = now;
        pressed = false;
        visible = false;
        if (!layout.shown[1] || (pads.empty() && !keyboard_touch)) {
            last_active = 0;
            return;
        }

        const auto velocity = [](int value) {
            constexpr int deadzone = 6000;
            const int magnitude = std::max(0, std::min(std::abs(value), 32767) - deadzone);
            return float(value < 0 ? -magnitude : magnitude) / (32767 - deadzone);
        };
        const Settings &s = settings();
        const auto x_axis = s.swap_sticks ? SDL_GAMEPAD_AXIS_LEFTX : SDL_GAMEPAD_AXIS_RIGHTX;
        const auto y_axis = s.swap_sticks ? SDL_GAMEPAD_AXIS_LEFTY : SDL_GAMEPAD_AXIS_RIGHTY;
        float dx = 0, dy = 0;
        pressed = keyboard_touch;
        for (SDL_Gamepad *pad : pads) {
            if (dx == 0 && dy == 0) {
                dx = velocity(SDL_GetGamepadAxis(pad, x_axis));
                dy = velocity(SDL_GetGamepadAxis(pad, y_axis));
            }
            pressed |= pad_pressed(pad, s.pad[C_TOUCH]);
        }
        x = std::clamp(x + dx * seconds, 0.0f, 1.0f);
        y = std::clamp(y + dy * seconds * BOTTOM_WIDTH / SCREEN_HEIGHT, 0.0f, 1.0f);
        if (dx != 0 || dy != 0 || pressed) last_active = now;
        visible = last_active != 0 && now - last_active < 3000;

        if (pressed) {
            const SDL_FRect &crop = layout.src[1];
            in.touching = true;
            in.touch_x = uint16_t(crop.x + x * (crop.w - 1));
            in.touch_y = uint16_t(crop.y + y * (crop.h - 1));
        }
    }

    void draw(SDL_Renderer *renderer, const Layout &layout) const {
        if (!visible || !layout.shown[1]) return;
        const SDL_FRect &screen = layout.rect[1];
        constexpr float size = 8;
        SDL_FRect marker = {screen.x + x * (screen.w - size), screen.y + y * (screen.h - size), size, size};
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
        SDL_RenderFillRect(renderer, &marker);
        marker = {marker.x + 1, marker.y + 1, size - 2, size - 2};
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);
        if (pressed) SDL_RenderFillRect(renderer, &marker);
        else SDL_RenderRect(renderer, &marker);
    }
};

// The part of the window clear of rounded corners and the camera, in pixels.
SDL_FRect touch_area(SDL_Window *window) {
    int width = 0, height = 0;
    SDL_GetWindowSizeInPixels(window, &width, &height);
    SDL_Rect safe{};
    if (!SDL_GetWindowSafeArea(window, &safe) || safe.w <= 0 || safe.h <= 0) return {0, 0, float(width), float(height)};
    const float density = SDL_GetWindowPixelDensity(window);
    return {safe.x * density, safe.y * density, safe.w * density, safe.h * density};
}

#ifdef __ANDROID__
// SDL stops the window's thread while the app is in the background. The guest runs on its own
// threads, so it waits here at its next frame instead of playing on unseen.

bool SDLCALL watch_background(void *, SDL_Event *event) {
    if (event->type == SDL_EVENT_WILL_ENTER_BACKGROUND) in_background = true;
    if (event->type == SDL_EVENT_DID_ENTER_FOREGROUND) audio_stuck_since = 0, in_background = false, in_background.notify_all();
    return true;
}
void wait_for_foreground() { in_background.wait(true); }
#else
void wait_for_foreground() {}
#endif

SDL_ScaleMode scale_mode() {"""),
        ("void present(int screen, const uint8_t *rgba, int width, int height) {\n",
         "void present(int screen, const uint8_t *rgba, int width, int height) {\n    wait_for_foreground();\n"),
        ("void present_gpu(int screen, SDL_GPUTexture *texture, int width, int height) {\n",
         "void present_gpu(int screen, SDL_GPUTexture *texture, int width, int height) {\n    wait_for_foreground();\n"),
        ("    s.load();\n    if (cli_dump) {",
         "    s.load();\n#ifdef __ANDROID__\n    SDL_AddEventWatch(watch_background, nullptr);\n#endif\n    if (cli_dump) {"),
        ("    std::vector<SDL_Gamepad *> pads;", """    std::vector<SDL_Gamepad *> pads;
    GamepadTouch pad_touch;
    TouchControls touch_controls;
    ControlsMenu controls_menu;
    if (!controls_menu.init(window, renderer)) LOG("Cannot initialize the controls menu: %s", SDL_GetError());
    bool swap_was_pressed = false;"""),
        ("        while (SDL_PollEvent(&e)) {\n            switch (e.type)",
         "        while (SDL_PollEvent(&e)) {\n            if (controls_menu.event(e, s)) continue;\n            switch (e.type)"),
        ("                if (e.key.repeat) break;",
         """                if (e.key.repeat || std::find(std::begin(s.keys), std::end(s.keys), int(e.key.scancode)) !=
                                        std::end(s.keys)) break;"""),
        ("                if (e.key.scancode == SDL_SCANCODE_TAB) s.swap_screens = !s.swap_screens, relayout();\n", ""),
        ("""            case SDL_EVENT_GAMEPAD_BUTTON_DOWN:
                if (e.gbutton.button == SDL_GAMEPAD_BUTTON_RIGHT_STICK) s.swap_screens = !s.swap_screens, relayout();
                break;
""", ""),
        (span(sdl, "        Input in;\n        in.buttons = keyboard_buttons", "        {\n            std::lock_guard lk(input_lock);"),
         """        Input in;
        bool swap_pressed = false;
        if (!controls_menu.blocks_gameplay()) {
            const bool *keys = SDL_GetKeyboardState(nullptr);
            float mx, my, lx = 0, ly = 0, tx = 0, ty = 0;
            const auto mouse = SDL_GetMouseState(&mx, &my);
            const bool touch_enabled = TouchControls::enabled();
            // SDL also reports the first finger as a mouse
            const auto mouse_buttons = touch_enabled || controls_menu.captures_mouse(mx, my) ? 0u : mouse;
            const bool on_touch_screen = SDL_RenderCoordinatesFromWindow(renderer, mx, my, &lx, &ly) &&
                                         layout.touch_at(lx, ly, tx, ty);
            const bool mouse_touch = on_touch_screen && mouse_pressed(mouse_buttons, s.mouse[C_TOUCH]);
            const auto mouse_action = [&](int i) { return !mouse_touch && mouse_pressed(mouse_buttons, s.mouse[i]); };
            in.buttons = digital_buttons([&](int i) { return key_pressed(keys, s.keys[i]) || mouse_action(i); },
                                         in.circle_x, in.circle_y);
            swap_pressed = key_pressed(keys, s.keys[C_SWAP_SCREENS]) || mouse_action(C_SWAP_SCREENS);
            for (SDL_Gamepad *pad : pads) {
                in.buttons |= gamepad_buttons(pad, in.circle_x, in.circle_y);
                swap_pressed |= pad_pressed(pad, s.pad[C_SWAP_SCREENS]);
            }
            if (touch_enabled) {
                SDL_FRect bottom{};
                if (layout.shown[1]) {
                    const SDL_FRect &r = layout.rect[1];
                    float right = 0, lower = 0;
                    SDL_RenderCoordinatesToWindow(renderer, r.x, r.y, &bottom.x, &bottom.y);
                    SDL_RenderCoordinatesToWindow(renderer, r.x + r.w, r.y + r.h, &right, &lower);
                    const float density = SDL_GetWindowPixelDensity(window);
                    bottom = {bottom.x * density, bottom.y * density, (right - bottom.x) * density,
                              (lower - bottom.y) * density};
                }
                const auto touch = touch_controls.update(TouchControls::fingers(window), touch_area(window), bottom,
                                                         pads.empty());
                in.buttons |= touch.buttons;
                swap_pressed |= touch.swap_screens;
                if (touch.stick_x != 0 || touch.stick_y != 0) {
                    in.circle_x = int16_t(touch.stick_x * CIRCLE_MAX);
                    in.circle_y = int16_t(touch.stick_y * CIRCLE_MAX);
                }
                if (touch.touching) {
                    const SDL_FRect &r = layout.src[1];
                    in.touching = true;
                    in.touch_x = uint16_t(r.x + (touch.touch_x - bottom.x) * r.w / bottom.w);
                    in.touch_y = uint16_t(r.y + (touch.touch_y - bottom.y) * r.h / bottom.h);
                }
            }
            pad_touch.update(pads, layout, in, key_pressed(keys, s.keys[C_TOUCH]));
            if (mouse_touch) {
                in.touching = true;
                in.touch_x = uint16_t(tx);
                in.touch_y = uint16_t(ty);
            }
        }
        if (swap_pressed && !swap_was_pressed) {
            s.swap_screens = !s.swap_screens;
            relayout();
        }
        swap_was_pressed = swap_pressed;
"""),
        ("        if (!message.empty() && SDL_GetTicks() < message_until)",
         "        if (!controls_menu.blocks_gameplay()) pad_touch.draw(renderer, layout);\n"
         "        if (TouchControls::enabled() && pads.empty() && !controls_menu.blocks_gameplay()) {\n"
         "            SDL_SetRenderLogicalPresentation(renderer, 0, 0, SDL_LOGICAL_PRESENTATION_DISABLED);\n"
         "            touch_controls.draw(renderer, touch_area(window));\n"
         "            SDL_SetRenderLogicalPresentation(renderer, int(layout.w), int(layout.h), SDL_LOGICAL_PRESENTATION_LETTERBOX);\n"
         "        }\n"
         "        if (!message.empty() && SDL_GetTicks() < message_until)"),
        ("        // YW2_WINDOW_SCREENSHOT=", "        // A phone with a gamepad shows only the game. Touching it brings the button back for a moment.\n"
         "        static uint64_t last_finger = 0;\n"
         "        if (TouchControls::enabled() && !TouchControls::fingers(window).empty()) last_finger = SDL_GetTicks();\n"
         "        controls_menu.show_button = !TouchControls::enabled() || pads.empty() ||\n"
         "                                    (last_finger && SDL_GetTicks() - last_finger < 3000);\n"
         "        controls_menu.draw(renderer, s);\n        // YW2_WINDOW_SCREENSHOT="),
    ])
    header = frontend / "frontend.h"
    change(header, [
        (span(header, "// Shows the launcher", "\n} // namespace frontend"),
         '// The main thread draws both screens while the native game code runs on its own thread.\n'
         '[[noreturn]] void run(void (*start)(const char *dump), const char *cli_dump);\n')
    ])
    games = frontend / "games.h"
    change(games, [
        (span(games, "inline constexpr GameInfo GAMES[]", "inline constexpr int GAME_COUNT"),
         'inline constexpr GameInfo GAMES[] = {{"lm2", "Luigi\'s Mansion 2", ""}};\n'),
        (span(games, "inline constexpr KnownDump KNOWN_DUMPS[]", "};") + "};",
         'inline constexpr KnownDump KNOWN_DUMPS[] = {\n'
         '    {0x0004000000076500, "lm2", "", "LuigisMansion2", Region::EUR},\n};'),
    ])
    platform = src / "platform.cpp"
    change(platform, [
        ('#include "log.h"\n', '#include "log.h"\n#include <SDL3/SDL.h>\n'),
        (span(platform, "        std::filesystem::path base;", "        std::filesystem::create_directories(d);"),
         '''        const char *override_path = std::getenv("LGM2_DATA_DIR");
        const char *base = SDL_GetBasePath();
        if (!base && (!override_path || !*override_path)) fatal("could not find the executable directory");
        auto d = override_path && *override_path ? std::filesystem::path(override_path)
                                                 : std::filesystem::path(base) / "userdata";
'''),
        ('"YW2_STATE_DIR"', '"LGM2_SAVE_DIR"'),
    ])
    settings = frontend / "settings.h"
    change(settings, [
        ("C_CIRCLE_UP, C_CIRCLE_DOWN, C_CIRCLE_LEFT, C_CIRCLE_RIGHT, CONTROL_COUNT",
         "C_CIRCLE_UP, C_CIRCLE_DOWN, C_CIRCLE_LEFT, C_CIRCLE_RIGHT, C_TOUCH, C_SWAP_SCREENS, CONTROL_COUNT"),
        ("    int pad[CONTROL_COUNT];  // controller binding codes",
         "    int pad[CONTROL_COUNT];  // controller binding codes\n"
         "    int mouse[CONTROL_COUNT]; // SDL mouse button numbers, or 0\n"
         "    bool swap_sticks = false;"),
        ("    void save() const;", "    bool save() const;"),
        ("    int hud_size = 80;", "    int hud_size = 100;"),
        ("    int camera_zoom = 90;", "    int camera_zoom = 100;"),
        ("    int language = 1;", "    int language = 2;"),
    ])
    # SDL scancodes are physical positions. WASD scancodes are ZQSD on AZERTY.
    controls = frontend / "settings.cpp"
    change(controls, [
        ("SDL_SCANCODE_U,    SDL_SCANCODE_Q,", "SDL_SCANCODE_U,    SDL_SCANCODE_LSHIFT,"),
        ('    {"circle_right", "Circle Pad Right", 0},',
         '    {"circle_right", "Circle Pad Right", 0},\n'
         '    {"touch", "Touch Screen", 0},\n'
         '    {"swap_screens", "Swap Screens", 0},'),
        ("        SDL_SCANCODE_W,      SDL_SCANCODE_S,         SDL_SCANCODE_A,    SDL_SCANCODE_D,",
         "        SDL_SCANCODE_W,      SDL_SCANCODE_S,         SDL_SCANCODE_A,    SDL_SCANCODE_D,\n"
         "        SDL_SCANCODE_UNKNOWN, SDL_SCANCODE_TAB,"),
        ("        PAD_NONE,                     PAD_NONE,                     PAD_NONE,",
         "        PAD_NONE,                     PAD_NONE,                     PAD_NONE,\n"
         "        SDL_GAMEPAD_BUTTON_RIGHT_STICK, SDL_GAMEPAD_BUTTON_LEFT_STICK,"),
        ("    for (int i = 0; i < CONTROL_COUNT; i++) keys[i] = KEYS[i], pad[i] = PAD[i];",
         """    for (int i = 0; i < CONTROL_COUNT; ++i) {
        keys[i] = KEYS[i];
        pad[i] = PAD[i];
        mouse[i] = 0;
    }
    mouse[C_TOUCH] = SDL_BUTTON_LEFT;
    swap_sticks = false;"""),
        ('        else if (k == "language")',
         '        else if (k == "swap_sticks") swap_sticks = b;\n        else if (k == "language")'),
        ('                if (k == std::string("pad_") + CONTROLS[i].id) pad[i] = pad_from_id(v);',
         '''                if (k == std::string("pad_") + CONTROLS[i].id) pad[i] = pad_from_id(v);
                if (k == std::string("mouse_") + CONTROLS[i].id) {
                    const int button = std::atoi(v.c_str());
                    mouse[i] = button >= SDL_BUTTON_LEFT && button <= SDL_BUTTON_X2 ? button : 0;
                }'''),
        ("void Settings::save() const {\n    std::ofstream f(file());",
         """bool Settings::save() const {
    const auto destination = file();
    auto pending = destination;
    pending += ".pending-" + std::to_string(platform::instance_slot());
    std::ofstream f(pending);"""),
        ('      << "language=" << language << "\\n"',
         '      << "swap_sticks=" << swap_sticks << "\\n"\n      << "language=" << language << "\\n"'),
        ('        f << "pad_" << CONTROLS[i].id << "=" << pad_id(pad[i]) << "\\n";\n    }\n}',
         '''        f << "pad_" << CONTROLS[i].id << "=" << pad_id(pad[i]) << "\\n";
        f << "mouse_" << CONTROLS[i].id << "=" << mouse[i] << "\\n";
    }
    f.close();
    std::error_code error;
    if (f) {
        std::filesystem::rename(pending, destination, error);
        if (!error) return true;
    }
    std::filesystem::remove(pending, error);
    return false;
}'''),
    ])
    svc = src / "kernel" / "svc.cpp"
    change(svc, [
        ("#include <cstring>\n", "#include <cstring>\n#include <cstdlib>\n"),
        ("    uint32_t r = kernel::dispatch(lk, ctx, imm, addr);", """    static bool first_sleep = true;
    if (first_sleep && imm == 0x0a && std::getenv("LGM2_TRACE_FIRST_SLEEP")) {
        first_sleep = false;
        LOG("first sleep: r0=%08x r1=%08x lr=%08x", ctx->r[0], ctx->r[1], ctx->r[14]);
        print_trace();
    }
    uint32_t r = kernel::dispatch(lk, ctx, imm, addr);"""),
    ])
    kernel = src / "kernel" / "kernel.cpp"
    change(kernel, [
        ('#include <random>\n', '#include <random>\n#ifdef __ANDROID__\n#include <cstring>\n#include <pthread.h>\n#endif\n'),
        ("        t->host = std::thread(thread_main, t);\n        t->host.detach();", """#ifdef __ANDROID__
        // Recompiled code nests as deeply as the guest's calls, and Android threads get 1 MiB.
        pthread_attr_t attributes;
        pthread_attr_init(&attributes);
        pthread_attr_setstacksize(&attributes, 8 << 20);
        auto *start = new std::shared_ptr<Thread>(t);
        pthread_t host;
        const int error = pthread_create(&host, &attributes, [](void *argument) -> void * {
            std::unique_ptr<std::shared_ptr<Thread>> owned(static_cast<std::shared_ptr<Thread> *>(argument));
            auto thread = *owned;
            owned.reset();
            thread_main(thread);
            return nullptr;
        }, start);
        pthread_attr_destroy(&attributes);
        if (error) fatal("could not start a guest thread: %s", std::strerror(error));
        pthread_detach(host);
#else
        t->host = std::thread(thread_main, t);
        t->host.detach();
#endif"""),
        ("    // WIFI_MACADDR:", """    // LM2 polls the PTM readiness byte before querying RUNNING_HW.
    // The earlier cases supply the game's retail hardware identity.
    *mem::ptr(mem::SHARED_PAGE + 0x86) = 1;
    // WIFI_MACADDR:"""),
    ])
    apt = src / "hle" / "apt.cpp"
    change(apt, [
        ("namespace hle {\nnamespace {", "namespace hle {\nvoid reply_lm2_shared_font(Request &req);\nnamespace {"),
        ("        case 0x004B:", """        case 0x0044: // GetSharedFont
            reply_lm2_shared_font(req);
            break;
        case 0x004B:"""),
    ])
    gpu = src / "video" / "gpu" / "gpu.cpp"
    gpu_header = src / "video" / "gpu" / "gpu.h"
    change(gpu_header, [
        ("void end_draw();", """struct NativeVertices {
    uint32_t *attributes;
    uint32_t *indices;
    bool raw;
};
struct RawVertexInput {
    const uint8_t *data = nullptr;
    uint32_t bytes = 0, stride = 0;
    uint16_t formats[16]{}; // byte offset, element type, component count
};
NativeVertices begin_native_vertices(uint32_t vertex_count, uint32_t index_count, uint32_t attribute_count,
                                    const uint32_t semantic_map[24], uint64_t revision, const RawVertexInput &raw);
uint32_t *begin_indexed_vertices(const Vertex *shaded, uint32_t vertex_count, uint32_t index_count);
void end_draw();"""),
    ])
    change(gpu, [
        ('#include "gpu.h"\n', '#include "gpu.h"\n#include "pica_shader_spirv.h"\n'),
        ('#include "shaders.inc"', """#include "shaders.inc"
#ifdef LGM2_GPU_VERTEX_SHADER
#include "lm2_gpu_vertex.inc"
#endif"""),
        ("SDL_GPUTextureFormat depth_format;",
         "SDL_GPUShader *vs_native;\nbool quantized_lcd;\nSDL_GPUTextureFormat depth_format;"),
        ("SDL_GPUTextureFormat depth_format;",
         """SDL_GPUTextureFormat depth_format;
bool supports_depth16;

SDL_GPUTextureFormat surface_depth_format(uint32_t guest_format) {
    return guest_format == 0 && supports_depth16 ? SDL_GPU_TEXTUREFORMAT_D16_UNORM : depth_format;
}"""),
        ("    s->tex = depth ? make_texture(s->tw, s->th, depth_format, SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET)",
         "    s->tex = depth ? make_texture(s->tw, s->th, surface_depth_format(format), SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET)"),
        ("stencil_zfail, stencil_zpass, stencil_read, stencil_write, has_depth, wdepth, pad[2];",
         """stencil_zfail, stencil_zpass, stencil_read, stencil_write, has_depth, wdepth, depth_format, cull;
    uint8_t native, pad[3];"""),
        ("    info.vertex_shader = vs_pica, info.fragment_shader =",
         """    info.vertex_shader = k.native ? vs_native : vs_pica;
#ifdef LGM2_GPU_SPECIALIZED
    if (k.native > 1) info.vertex_shader = get_spirv_vertex_shader(k.native);
#endif
    info.fragment_shader ="""),
        ('    if (!p) fatal("GPU pipeline: %s", SDL_GetError());',
         """    if (!p && k.native > 1) {
        LOG("gpu: specialized vertex pipeline unavailable: %s", SDL_GetError());
        pipelines[key] = nullptr;
        return nullptr;
    }
    if (!p) fatal("GPU pipeline: %s", SDL_GetError());"""),
        ("    SDL_GPUVertexAttribute attrs[6];", "    SDL_GPUVertexAttribute attrs[16];"),
        ("""    info.vertex_input_state.vertex_buffer_descriptions = &vb;
    info.vertex_input_state.num_vertex_buffers = 1;
    info.vertex_input_state.vertex_attributes = attrs;
    info.vertex_input_state.num_vertex_attributes = 6;""",
         """    if (!k.native) {
        info.vertex_input_state.vertex_buffer_descriptions = &vb;
        info.vertex_input_state.num_vertex_buffers = 1;
        info.vertex_input_state.vertex_attributes = attrs;
        info.vertex_input_state.num_vertex_attributes = 6;
    }
#ifdef LGM2_GPU_SPECIALIZED
    if (k.native > 1) {
        const auto &layout = get_spirv_vertex_layout(k.native);
        if (layout.stride) {
            static constexpr SDL_GPUVertexElementFormat floats[] = {
                SDL_GPU_VERTEXELEMENTFORMAT_FLOAT, SDL_GPU_VERTEXELEMENTFORMAT_FLOAT2,
                SDL_GPU_VERTEXELEMENTFORMAT_FLOAT3, SDL_GPU_VERTEXELEMENTFORMAT_FLOAT4
            };
            static constexpr SDL_GPUVertexElementFormat integers[][2] = {
                {SDL_GPU_VERTEXELEMENTFORMAT_BYTE2, SDL_GPU_VERTEXELEMENTFORMAT_BYTE4},
                {SDL_GPU_VERTEXELEMENTFORMAT_UBYTE2, SDL_GPU_VERTEXELEMENTFORMAT_UBYTE4},
                {SDL_GPU_VERTEXELEMENTFORMAT_SHORT2, SDL_GPU_VERTEXELEMENTFORMAT_SHORT4}
            };
            vb.pitch = layout.stride;
            for (uint32_t i = 0; i < layout.inputs; ++i) {
                const uint32_t value = layout.formats[i], type = (value >> 8) & 3, count = value >> 10;
                const auto format = type == 3 ? floats[count - 1] : integers[type][count > 2];
                attrs[i] = {i, 0, format, value & 255};
            }
            info.vertex_input_state.vertex_buffer_descriptions = &vb;
            info.vertex_input_state.num_vertex_buffers = 1;
            info.vertex_input_state.vertex_attributes = attrs;
            info.vertex_input_state.num_vertex_attributes = layout.inputs;
        }
    }
#endif"""),
        ("    info.rasterizer_state.cull_mode = SDL_GPU_CULLMODE_NONE; // culled per triangle on the CPU",
         """    info.rasterizer_state.cull_mode = k.cull ? SDL_GPU_CULLMODE_BACK : SDL_GPU_CULLMODE_NONE;
    info.rasterizer_state.front_face = k.cull == 1 ? SDL_GPU_FRONTFACE_CLOCKWISE
                                                  : SDL_GPU_FRONTFACE_COUNTER_CLOCKWISE;"""),
        ("struct DrawRec {", """struct NativeUniforms {
    float depth[4], viewport[4];
    uint32_t attributes[4], program[4], uniforms[4];
};
static_assert(sizeof(NativeUniforms) == 80);

struct DrawRec {
    PipelineKey key;
    bool native, indexed, raw;
    uint32_t first_index;
    NativeUniforms native_uniforms;"""),
        ("std::vector<DrawRec> batch;", """std::vector<DrawRec> batch;
std::vector<uint32_t> native_data, batch_indices;
uint32_t native_code, native_swizzle;
bool native_program_cached = false;

uint32_t append_native(const void *source, size_t words) {
    const size_t begin = native_data.size();
    native_data.resize(begin + words);
    if (source) std::memcpy(native_data.data() + begin, source, words * sizeof(uint32_t));
    return uint32_t(begin * sizeof(uint32_t));
}

void upload_indexed(SDL_GPUCommandBuffer *cmd, SDL_GPUBuffer **data, SDL_GPUBuffer **indices) {
    if (batch_indices.empty()) return;
    const uint32_t data_bytes = uint32_t(native_data.size() * sizeof(uint32_t));
    const uint32_t index_bytes = uint32_t(batch_indices.size() * sizeof(uint32_t));
    SDL_GPUTransferBufferCreateInfo transfer_info{SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD, data_bytes + index_bytes, 0};
    SDL_GPUTransferBuffer *transfer = SDL_CreateGPUTransferBuffer(dev, &transfer_info);
    SDL_GPUBufferCreateInfo data_info{SDL_GPU_BUFFERUSAGE_GRAPHICS_STORAGE_READ | SDL_GPU_BUFFERUSAGE_VERTEX, data_bytes, 0};
    SDL_GPUBufferCreateInfo index_info{SDL_GPU_BUFFERUSAGE_INDEX, index_bytes, 0};
    if (data_bytes) *data = SDL_CreateGPUBuffer(dev, &data_info);
    *indices = SDL_CreateGPUBuffer(dev, &index_info);
    if (!transfer || (data_bytes && !*data) || !*indices) fatal("GPU vertex buffers: %s", SDL_GetError());
    auto *mapped = static_cast<uint8_t *>(SDL_MapGPUTransferBuffer(dev, transfer, false));
    if (!mapped) fatal("GPU vertex upload mapping: %s", SDL_GetError());
    if (data_bytes) std::memcpy(mapped, native_data.data(), data_bytes);
    std::memcpy(mapped + data_bytes, batch_indices.data(), index_bytes);
    SDL_UnmapGPUTransferBuffer(dev, transfer);
    SDL_GPUCopyPass *copy = SDL_BeginGPUCopyPass(cmd);
    SDL_GPUTransferBufferLocation data_source{transfer, 0}, index_source{transfer, data_bytes};
    SDL_GPUBufferRegion data_dest{*data, 0, data_bytes}, index_dest{*indices, 0, index_bytes};
    if (data_bytes) SDL_UploadToGPUBuffer(copy, &data_source, &data_dest, false);
    SDL_UploadToGPUBuffer(copy, &index_source, &index_dest, false);
    SDL_EndGPUCopyPass(copy);
    SDL_ReleaseGPUTransferBuffer(dev, transfer);
}"""),
        ("                           uint32_t uniforms) {", "                           uint32_t uniforms, uint32_t storage = 0) {"),
        ("    info.num_uniform_buffers = uniforms;", "    info.num_uniform_buffers = uniforms;\n    info.num_storage_buffers = storage;"),
        ("    vs_pica = make_shader(SPIRV_pica_vert, sizeof SPIRV_pica_vert, SDL_GPU_SHADERSTAGE_VERTEX, 0, 1);",
         """    vs_pica = make_shader(SPIRV_pica_vert, sizeof SPIRV_pica_vert, SDL_GPU_SHADERSTAGE_VERTEX, 0, 1);
#ifdef LGM2_GPU_VERTEX_SHADER
    if (std::getenv("LGM2_GPU_VERTICES")) {
        vs_native = make_shader(LM2_GPU_VERTEX, sizeof LM2_GPU_VERTEX, SDL_GPU_SHADERSTAGE_VERTEX, 0, 1, 1);
        if (vs_native) LOG("gpu: PICA vertex programs run on Vulkan for large triangle lists");
    }
#endif"""),
        ("    fs_blit = make_shader(SPIRV_blit_lcd_frag, sizeof SPIRV_blit_lcd_frag, SDL_GPU_SHADERSTAGE_FRAGMENT, 1, 1);",
         """#ifdef LGM2_GPU_VERTEX_SHADER
    if (!std::getenv("LGM2_GPU_LCD_READBACK")) {
        fs_blit = make_shader(LM2_GPU_LCD, sizeof LM2_GPU_LCD, SDL_GPU_SHADERSTAGE_FRAGMENT, 1, 1);
        quantized_lcd = fs_blit != nullptr;
    }
#endif
    if (!fs_blit)
        fs_blit = make_shader(SPIRV_blit_lcd_frag, sizeof SPIRV_blit_lcd_frag, SDL_GPU_SHADERSTAGE_FRAGMENT, 1, 1);"""),
        ("    d.pipeline = pipeline(k);", "    d.key = k;"),
        ("void end_draw() {\n    if (cur_skip) return;",
         """NativeVertices begin_native_vertices(uint32_t vertex_count, uint32_t index_count, uint32_t attribute_count,
                                    const uint32_t semantic_map[24], uint64_t revision, const RawVertexInput &raw) {
    static const bool cpu_only = std::getenv("LGM2_CPU_VERTEX") || std::getenv("LGM2_INTERPRET_VERTEX");
    if (cpu_only || cur_skip || interp_on || interp_wanted || cur_ky != 1.0f || hud_scale() < 1.0f) return {};
    uint8_t native = vs_native ? 1 : 0;
    bool use_raw = false;
#ifdef LGM2_GPU_SPECIALIZED
    if (!native && vertex_count >= 256) {
        const uint64_t inputs = regs[VS_INPUT_MAP_LO] | (uint64_t(regs[VS_INPUT_MAP_HI]) << 32);
        VertexShaderLayout layout{attribute_count, inputs, {}};
        std::copy_n(semantic_map, layout.semantics.size(), layout.semantics.begin());
        layout.stride = raw.stride;
        std::copy_n(raw.formats, layout.formats.size(), layout.formats.begin());
        native = find_spirv_vertex_shader(dev, vs, regs[VS_ENTRY] & 0xffff, revision, layout);
        use_raw = native && layout.stride;
        if (!native && layout.stride) {
            layout.stride = 0;
            layout.formats = {};
            native = find_spirv_vertex_shader(dev, vs, regs[VS_ENTRY] & 0xffff, revision, layout);
        }
    }
#endif
    if (!native) return {};
    PipelineKey key = cur.key;
    key.native = native;
    key.cull = cur_cull <= 2 ? uint8_t(cur_cull) : 0;
    SDL_GPUGraphicsPipeline *native_pipeline = pipeline(key);
    if (!native_pipeline) return {};
    NativeUniforms &u = cur.native_uniforms;
    std::memcpy(u.depth, cur.depth_map, sizeof(u.depth));
    u.viewport[0] = cur_refit ? refit_ax : 1.0f;
    u.viewport[1] = cur_refit ? refit_bx : 0.0f;
    u.viewport[2] = cur_refit ? refit_ay : 1.0f;
    u.viewport[3] = cur_refit ? refit_by : 0.0f;
    if (native == 1 && (!native_program_cached ||
        std::memcmp(native_data.data() + native_code / 4, vs.code, sizeof(vs.code)) ||
        std::memcmp(native_data.data() + native_swizzle / 4, vs.swizzle, sizeof(vs.swizzle)))) {
        native_code = append_native(vs.code, std::size(vs.code));
        native_swizzle = append_native(vs.swizzle, std::size(vs.swizzle));
        native_program_cached = true;
    }
    u.program[0] = native_code;
    u.program[1] = native_swizzle;
    u.program[2] = append_native(vs.f, sizeof(vs.f) / 4);
    u.program[3] = regs[VS_ENTRY] & 0xffff;
    u.uniforms[0] = native == 1 ? append_native(vs.i, sizeof(vs.i) / 4) : 0;
    u.uniforms[1] = vs.b;
    u.uniforms[2] = native == 1 ? append_native(semantic_map, 24) : 0;
    if (use_raw) {
        u.attributes[0] = append_native(nullptr, (size_t(raw.bytes) + 15) / 16 * 4);
        std::memcpy(native_data.data() + u.attributes[0] / 4, raw.data, raw.bytes);
    } else {
        u.attributes[0] = append_native(nullptr, size_t(vertex_count) * attribute_count * 4);
    }
    u.attributes[1] = attribute_count;
    u.attributes[2] = regs[VS_INPUT_MAP_LO];
    u.attributes[3] = regs[VS_INPUT_MAP_HI];
    cur.native = true;
    cur.indexed = true;
    cur.raw = use_raw;
    cur.key = key;
    cur.pipeline = native_pipeline;
    cur.first_index = uint32_t(batch_indices.size());
    cur.count = index_count;
    batch_indices.resize(batch_indices.size() + index_count);
    return {native_data.data() + u.attributes[0] / 4, batch_indices.data() + cur.first_index, use_raw};
}

uint32_t *begin_indexed_vertices(const Vertex *shaded, uint32_t vertex_count, uint32_t index_count) {
    static const bool expanded = std::getenv("LGM2_EXPANDED_VERTICES") != nullptr;
    if (expanded || cur_skip || interp_on || interp_wanted || cur_ky != 1.0f || hud_scale() < 1.0f) return nullptr;
    // Store each transformed vertex once. Vulkan assembles and culls the triangle list.
    cur.indexed = true;
    cur.key.cull = cur_cull <= 2 ? uint8_t(cur_cull) : 0;
    cur.pipeline = pipeline(cur.key);
    cur.first = uint32_t(vertices.size());
    cur.first_index = uint32_t(batch_indices.size());
    cur.count = index_count;
    vertices.resize(vertices.size() + vertex_count);
    for (uint32_t i = 0; i < vertex_count; ++i) {
        const float *a = shaded[i].a;
        GpuVertex &g = vertices[cur.first + i];
        std::memcpy(g.pos, a + POS, sizeof(g.pos));
        if (cur_refit) {
            g.pos[0] = refit_ax * g.pos[0] + refit_bx * g.pos[3];
            g.pos[1] = refit_ay * g.pos[1] + refit_by * g.pos[3];
        }
        std::memcpy(g.color, a + COLOR, sizeof(g.color));
        std::memcpy(g.quat, a + QUAT, sizeof(g.quat));
        g.tc01[0] = a[TEX0], g.tc01[1] = a[TEX0 + 1], g.tc01[2] = a[TEX1], g.tc01[3] = a[TEX1 + 1];
        g.tc2w[0] = a[TEX2], g.tc2w[1] = a[TEX2 + 1], g.tc2w[2] = a[TEX0_W], g.tc2w[3] = 0;
        g.view[0] = a[VIEW], g.view[1] = a[VIEW + 1], g.view[2] = a[VIEW + 2], g.view[3] = 0;
    }
    batch_indices.resize(batch_indices.size() + index_count);
    return batch_indices.data() + cur.first_index;
}

void end_draw() {
    if (cur_skip) return;
    if (cur.indexed) {
        batch.push_back(cur);
        return;
    }"""),
        ("        cur.tris = cur_tris, cur.match = match_key(cur);\n        batch.push_back(cur);",
         "        cur.pipeline = pipeline(cur.key);\n        cur.tris = cur_tris, cur.match = match_key(cur);\n        batch.push_back(cur);"),
        ("    if (!vbuf) batch.clear(); // out of GPU memory: this batch is lost",
         """    SDL_GPUBuffer *native_buffer = nullptr, *index_buffer = nullptr;
    upload_indexed(cmd, &native_buffer, &index_buffer);"""),
        ("    for (const DrawRec &d : batch) {\n        begin_render_pass",
         "    for (const DrawRec &d : batch) {\n        if (!d.native && !vbuf) continue;\n        begin_render_pass"),
        ("        SDL_GPUBufferBinding vb{vbuf, 0};\n        SDL_BindGPUVertexBuffers(pass, 0, &vb, 1);",
         """        if (d.indexed) {
            SDL_GPUBufferBinding ib{index_buffer, 0};
            SDL_BindGPUIndexBuffer(pass, &ib, SDL_GPU_INDEXELEMENTSIZE_32BIT);
        }
        if (d.native) {
            SDL_BindGPUVertexStorageBuffers(pass, 0, &native_buffer, 1);
            if (d.raw) {
                SDL_GPUBufferBinding vb{native_buffer, d.native_uniforms.attributes[0]};
                SDL_BindGPUVertexBuffers(pass, 0, &vb, 1);
            }
        } else {
            SDL_GPUBufferBinding vb{vbuf, 0};
            SDL_BindGPUVertexBuffers(pass, 0, &vb, 1);
        }"""),
        ("""        SDL_PushGPUVertexUniformData(cmd, 0, d.depth_map, sizeof d.depth_map);
        SDL_PushGPUFragmentUniformData(cmd, 0, &d.fu, sizeof d.fu);
        SDL_DrawGPUPrimitives(pass, d.count, 1, d.first, 0);""",
         """        SDL_PushGPUFragmentUniformData(cmd, 0, &d.fu, sizeof d.fu);
        if (d.native) {
            SDL_PushGPUVertexUniformData(cmd, 0, &d.native_uniforms, sizeof(d.native_uniforms));
        } else {
            SDL_PushGPUVertexUniformData(cmd, 0, d.depth_map, sizeof d.depth_map);
        }
        if (d.indexed) {
            SDL_DrawGPUIndexedPrimitives(pass, d.count, 1, d.first_index, d.native ? 0 : int32_t(d.first), 0);
        } else {
            SDL_DrawGPUPrimitives(pass, d.count, 1, d.first, 0);
        }"""),
        ("    if (vbuf) SDL_ReleaseGPUBuffer(dev, vbuf);\n    batch.clear();",
         """    if (vbuf) SDL_ReleaseGPUBuffer(dev, vbuf);
    if (native_buffer) SDL_ReleaseGPUBuffer(dev, native_buffer);
    if (index_buffer) SDL_ReleaseGPUBuffer(dev, index_buffer);
    native_data.clear();
    batch_indices.clear();
    native_program_cached = false;
    batch.clear();"""),
        ("    info.target_info.depth_stencil_format = depth_format;",
         "    info.target_info.depth_stencil_format = surface_depth_format(k.depth_format);"),
        ("            s->twin = s->depth ? make_texture(s->tw, s->th, depth_format, SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET)",
         "            s->twin = s->depth ? make_texture(s->tw, s->th, surface_depth_format(s->format), SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET)"),
        ("    depth_format = SDL_GPU_TEXTUREFORMAT_D24_UNORM_S8_UINT;",
         """    supports_depth16 = SDL_GPUTextureSupportsFormat(dev, SDL_GPU_TEXTUREFORMAT_D16_UNORM, SDL_GPU_TEXTURETYPE_2D,
                                                       SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET);
    depth_format = SDL_GPU_TEXTUREFORMAT_D24_UNORM_S8_UINT;"""),
        ("    k.has_depth = d.depth != nullptr;",
         "    k.has_depth = d.depth != nullptr;\n    k.depth_format = k.has_depth ? uint8_t(dfmt) : 0;"),
        (span(gpu, "    SDL_GPUTexture *tmp = make_texture(w, h,", "    SDL_GPUCopyPass *copy = SDL_BeginGPUCopyPass(cmd);"),
         """    SDL_GPUCommandBuffer *cmd = SDL_AcquireGPUCommandBuffer(dev);
    if (!cmd) fatal("GPU readback command buffer: %s", SDL_GetError());
    SDL_GPUTexture *source = s->tex;
    if (s->tw != w || s->th != h) {
        source = make_texture(w, h, SDL_GPU_TEXTUREFORMAT_R8G8B8A8_UNORM,
                              SDL_GPU_TEXTUREUSAGE_SAMPLER | SDL_GPU_TEXTUREUSAGE_COLOR_TARGET);
        SDL_GPUBlitInfo blit{};
        blit.source.texture = s->tex;
        blit.source.y = uint32_t(s->margin * s->scale);
        blit.source.w = s->tw, blit.source.h = h * uint32_t(s->scale);
        blit.destination.texture = source;
        blit.destination.w = w, blit.destination.h = h;
        blit.load_op = SDL_GPU_LOADOP_DONT_CARE;
        blit.filter = SDL_GPU_FILTER_LINEAR;
        SDL_BlitGPUTexture(cmd, &blit);
    }
    // Readbacks are serialized by GSP and wait for completion before reusing the buffer.
    static SDL_GPUTransferBuffer *tb = nullptr;
    static uint32_t capacity = 0;
    const uint32_t bytes = w * h * 4;
    if (bytes > capacity) {
        if (tb) SDL_ReleaseGPUTransferBuffer(dev, tb);
        SDL_GPUTransferBufferCreateInfo tbi{SDL_GPU_TRANSFERBUFFERUSAGE_DOWNLOAD, bytes, 0};
        tb = SDL_CreateGPUTransferBuffer(dev, &tbi);
        if (!tb) fatal("GPU readback buffer: %s", SDL_GetError());
        capacity = bytes;
    }
"""),
        ("    src.texture = tmp, src.w = w, src.h = h, src.d = 1;",
         "    src.texture = source, src.w = w, src.h = h, src.d = 1;"),
        ("    SDL_WaitForGPUFences(dev, true, &fence, 1);\n    SDL_ReleaseGPUFence(dev, fence);",
         """    if (!fence || !SDL_WaitForGPUFences(dev, true, &fence, 1))
        fatal("GPU readback wait: %s", SDL_GetError());
    SDL_ReleaseGPUFence(dev, fence);"""),
        ("    const auto *rgba = static_cast<const uint8_t *>(SDL_MapGPUTransferBuffer(dev, tb, false));",
         "    const auto *rgba = static_cast<const uint8_t *>(SDL_MapGPUTransferBuffer(dev, tb, false));\n"
         "    if (!rgba) fatal(\"GPU readback mapping: %s\", SDL_GetError());"),
        ("    SDL_ReleaseGPUTransferBuffer(dev, tb);\n    SDL_ReleaseGPUTexture(dev, tmp);",
         "    if (source != s->tex) SDL_ReleaseGPUTexture(dev, source);"),
        ("    bool to_lcd = !(flags & 2) && !(flags & 0x20) && (((flags >> 12) & 7) <= 1);",
         """    // LM2 performs RGB transfers into padded scratch buffers before TextureCopy.
    // They must write guest memory; the LCD-only shortcut leaves that data stale.
    const bool bottom_rgb565 = quantized_lcd && in_h == 320 && flags == 0x00002000
        && (out == mem::VRAM_BASE + 0x68000 || out == mem::VRAM_BASE + 0x8d800);
    bool to_lcd = in_w == 240 && (in_h == 400 || in_h == 320)
        && in_w == out_w && in_h == out_h
        && !(flags & 2) && !(flags & 0x20) && (((flags >> 12) & 7) <= 1 || bottom_rgb565);"""),
        ("{int32_t(flags & 1), int32_t(hs), int32_t(vs), 0}};",
         "{int32_t(flags & 1), int32_t(hs), int32_t(vs), int32_t((flags >> 12) & 7)}};"),
    ])
    gsp = src / "hle" / "gsp.cpp"
    change(gsp, [
        ("#include <array>\n", "#include <array>\n#include <chrono>\n"),
        ("    uint32_t frames_rendered = 0; // display transfers to the top screen, for YW2_FPS",
         "    uint32_t frames_rendered = 0; // top-screen framebuffer swaps, for YW2_FPS"),
        ("        lcd[screen] = {info[1], info[3], info[4]};",
         "        lcd[screen] = {info[1], info[3], info[4]};\n"
         "        if (screen == 0) frames_rendered++;"),
        ("        static int vblanks = 0;\n        if (fps && ++vblanks % 300 == 0) { // every ~5 s",
         """        using Clock = std::chrono::steady_clock;
        static auto interval_start = Clock::now();
        const auto now = fps ? Clock::now() : interval_start;
        const double elapsed = std::chrono::duration<double>(now - interval_start).count();
        if (elapsed >= 5.0) {
            interval_start = now;"""),
        ("frames_rendered / 5.0, pica::time_commands.exchange(0) / 5e6, pica::time_setup.exchange(0) / 5e6,\n"
         "                pica::time_vertices.exchange(0) / 5e6, (long long)(pica::vertex_count.exchange(0) / 5),\n"
         "                pica::time_raster.exchange(0) / 5e6, pica::time_transfer.exchange(0) / 5e6);",
         "frames_rendered / elapsed, pica::time_commands.exchange(0) / (elapsed * 1e6),\n"
         "                pica::time_setup.exchange(0) / (elapsed * 1e6), pica::time_vertices.exchange(0) / (elapsed * 1e6),\n"
         "                static_cast<long long>(pica::vertex_count.exchange(0) / elapsed),\n"
         "                pica::time_raster.exchange(0) / (elapsed * 1e6), pica::time_transfer.exchange(0) / (elapsed * 1e6));"),
        ("            if ((c[3] >> 16) == 400) frames_rendered++;\n", ""),
    ])
    raster = src / "video" / "raster.cpp"
    change(raster, [
        ("    for (uint32_t base : {uint32_t(TEX0_ADDR), 0x095u, 0x09Du}) {",
         """    constexpr uint32_t texture_addresses[] = {TEX0_ADDR, 0x095, 0x09D};
    for (unsigned unit = 0; unit < 3; unit++) {
        if (!(regs[TEX_CONFIG] & (1u << unit))) continue;
        const uint32_t base = texture_addresses[unit];"""),
        ("    auto attr = [&](int i)", """    const uint32_t index = tiled_index(uint32_t(x), st.height - 1 - uint32_t(y), st.width);
    uint8_t *dp = st.depth ? st.depth + index * st.depth_bpp : nullptr;
    uint32_t stored = 0;
    uint32_t z = 0;
    if (dp) {
        stored = st.depth_format == 0 ? load16(dp) : dp[0] | (dp[1] << 8) | (dp[2] << 16);
        z = uint32_t(depth * float(st.depth_max));
        // A hidden fragment cannot change the buffer when stencil is off.
        if (!st.stencil && st.depth_test && !test(st.depth_func, z, stored)) return;
    }

    auto attr = [&](int i)"""),
        ("""    uint32_t index = tiled_index(uint32_t(x), st.height - 1 - uint32_t(y), st.width);

    // stencil and depth
    if (st.depth) {
        uint8_t *dp = st.depth + index * st.depth_bpp;
        uint32_t stored = st.depth_format == 0 ? load16(dp) : dp[0] | (dp[1] << 8) | (dp[2] << 16);
        uint8_t stencil = st.depth_format == 3 ? dp[3] : 0;
        uint32_t z = uint32_t(depth * float(st.depth_max));""",
         """    // stencil and depth
    if (dp) {
        uint8_t stencil = st.depth_format == 3 ? dp[3] : 0;"""),
        ("        if (st.depth_test && !test(st.depth_func, z, stored)) {\n"
         "            if (st.stencil) update_stencil(st.stencil_ops >> 4);",
         "        if (st.stencil && st.depth_test && !test(st.depth_func, z, stored)) {\n"
         "            update_stencil(st.stencil_ops >> 4);"),
        ("""    bool inside = true;
    for (int i = 0; i < 3 && inside; i++)
        for (int plane = 0; plane < 7 && inside; plane++) inside = plane_distance(in[i], plane, ky) >= 0;
    for (int plane = 0; plane < 7 && n >= 3 && !inside; plane++) {""",
         """    unsigned outside[3]{};
    for (int i = 0; i < 3; i++)
        for (int plane = 0; plane < 7; plane++)
            if (!(plane_distance(in[i], plane, ky) >= 0)) outside[i] |= 1u << plane;
    if (outside[0] & outside[1] & outside[2]) return;
    const unsigned crossed = outside[0] | outside[1] | outside[2];
    for (int plane = 0; plane < 7 && n >= 3 && crossed; plane++) {
        if (!(crossed & (1u << plane))) continue;"""),
    ])
    pica = src / "video" / "pica.cpp"
    change(pica, [
        ('#include "gpu/gpu.h"\n', '#include "gpu/gpu.h"\n#include "pica_shader_jit.h"\n'),
        ("#include <condition_variable>\n", "#include <atomic>\n"),
        ("ShaderSetup vs;", "ShaderSetup vs;\nstatic uint64_t shader_revision = 0;"),
        ("    uint32_t stride, type, count;", "    uint32_t stride, type, count, address;"),
        ("                attrs[attr] = {nullptr, stride, type, count};\n                uint32_t addr = base + r[0] + offset;",
         "                uint32_t addr = base + r[0] + offset;\n                attrs[attr] = {nullptr, stride, type, count, addr};"),
        ("    void read(uint32_t index, Vec4 out[16]) const {",
         """    gpu::RawVertexInput raw_input(uint32_t first, uint32_t last, uint32_t count) const {
        gpu::RawVertexInput raw;
        if (!count || count > attr_count || count > 12 || (((1u << count) - 1) & fixed_mask)) return raw;
        const uint32_t stride = attrs[0].stride;
        if (!stride || (stride & 3)) return raw;
        uint32_t base = attrs[0].address;
        for (uint32_t i = 0; i < count; ++i) {
            if (!attrs[i].data || attrs[i].stride != stride) return raw;
            base = std::min(base, attrs[i].address);
        }
        if (base & 3) return raw;
        uint32_t tail = 0;
        for (uint32_t i = 0; i < count; ++i) {
            const auto &attr = attrs[i];
            const uint32_t size = attr_type_size(attr.type), offset = attr.address - base;
            const uint32_t width = attr.type == 3 ? attr.count : attr.count <= 2 ? 2 : 4;
            if (offset >= stride || offset + width * size > stride || (offset & (size - 1))) return {};
            raw.formats[i] = uint16_t(offset | (attr.type << 8) | (attr.count << 10));
            tail = std::max(tail, offset + width * size);
        }
        const uint64_t start = uint64_t(base) + uint64_t(first) * stride;
        const uint64_t bytes = uint64_t(last - first) * stride + tail;
        if (start + bytes > UINT32_MAX) return {};
        raw.data = phys(uint32_t(start), uint32_t(bytes));
        if (!raw.data) return {};
        raw.bytes = uint32_t(bytes);
        raw.stride = stride;
        return raw;
    }

    void read(uint32_t index, Vec4 out[16]) const {"""),
        ("            vs.code[at & 4095] = value;",
         """            auto &word = vs.code[at & 4095];
            if (word != value) ++shader_revision;
            word = value;"""),
        ("            vs.swizzle[at & 127] = value;",
         """            auto &word = vs.swizzle[at & 127];
            if (word != value) ++shader_revision;
            word = value;"""),
        ("    OutputMap map;\n", """    OutputMap map;
    auto cpu_shader = [&]() -> CompiledVertex {
#ifdef LGM2_VERTEX_JIT
        static const bool interpret = std::getenv("LGM2_INTERPRET_VERTEX") != nullptr;
        if (!interpret) return find_compiled_shader(vs, map.entry, shader_revision);
#endif
        return nullptr;
    };
"""),
        ("shaded[k] = shade(attrs, map);", "shaded[k] = shade(attrs, map, compiled);"),
        ("e.v = shade(attrs, map);", "e.v = shade(attrs, map, compiled);"),
        ("Vertex v = shade(attrs, map);", "Vertex v = shade(attrs, map, compiled);"),
        (span(pica, "        if (lanes == 1 || count < 64)", "    void slice("),
         """        if (lanes == 1 || count < 256) return fn(0, count);
        job = &fn;
        job_count = count;
        pending.store(lanes - 1, std::memory_order_relaxed);
        generation.fetch_add(1, std::memory_order_release);
        generation.notify_all();
        slice(0, fn, count);
        for (int left = pending.load(std::memory_order_acquire); left;
             left = pending.load(std::memory_order_acquire)) {
            pending.wait(left, std::memory_order_acquire);
        }
    }

private:
    int lanes = 1;
    std::atomic<int> pending{0};
    std::atomic<uint64_t> generation{0};
    size_t job_count = 0;
    const std::function<void(size_t, size_t)> *job = nullptr;

"""),
        (span(pica, "        uint64_t seen = 0;", "\n};\n\nWorkers &workers"),
         """        uint64_t seen = 0;
        for (;;) {
            generation.wait(seen, std::memory_order_acquire);
            seen = generation.load(std::memory_order_acquire);
            slice(lane, *job, job_count);
            if (pending.fetch_sub(1, std::memory_order_acq_rel) == 1) pending.notify_one();
        }
    }"""),
        (span(pica, "            Vec4 v = {{0, 0, 0, 1}};", "            out[i] = v;"),
         """            Vec4 v = {{0, 0, 0, 1}};
            const uint8_t *p = a.data + size_t(index) * a.stride;
            switch (a.type) {
            case 0:
                for (uint32_t c = 0; c < a.count; ++c) v[c] = float(int8_t(p[c]));
                break;
            case 1:
                for (uint32_t c = 0; c < a.count; ++c) v[c] = float(p[c]);
                break;
            case 2:
                for (uint32_t c = 0; c < a.count; ++c) v[c] = float(int16_t(load16(p + 2 * c)));
                break;
            default:
                std::memcpy(v.v, p, a.count * sizeof(float));
                break;
            }
"""),
        (span(pica, "struct OutputMap {", "    // colors are clamped"),
         """struct OutputMap {
    struct Component {
        uint8_t reg, lane, semantic;
    };
    Component components[28];
    uint8_t input_map[16];
    uint32_t output_count = 0;
    uint32_t input_count = (regs[VS_INPUT_CONFIG] & 0xF) + 1;
    uint32_t entry = regs[VS_ENTRY] & 0xFFFF;

    OutputMap() {
        const uint64_t inputs = regs[VS_INPUT_MAP_LO] | (uint64_t(regs[VS_INPUT_MAP_HI]) << 32);
        for (uint32_t i = 0; i < input_count; ++i) input_map[i] = (inputs >> (4 * i)) & 0xF;
        const uint32_t mask = regs[VS_OUTPUT_MASK] & 0xFFFF;
        const uint32_t count = regs[VS_OUTPUT_COUNT] & 7;
        uint32_t reg = 0;
        for (uint32_t k = 0; k < count; ++k) {
            while (reg < 16 && !((mask >> reg) & 1)) ++reg;
            if (reg >= 16) break;
            const uint32_t mapping = regs[VS_OUTPUT_MAP + k];
            for (unsigned lane = 0; lane < 4; ++lane) {
                const uint32_t semantic = (mapping >> (8 * lane)) & 0x1F;
                if (semantic < SEMANTIC_COUNT) {
                    components[output_count++] = {uint8_t(reg), uint8_t(lane), uint8_t(semantic)};
                }
            }
            ++reg;
        }
    }
};

Vertex shade(const Vec4 attrs[16], const OutputMap &map, CompiledVertex compiled = nullptr) {
    Vec4 in[16] = {}, out[16] = {};
    for (uint32_t i = 0; i < map.input_count; ++i) in[map.input_map[i]] = attrs[i];
    if (compiled) {
        Vec4 scratch[16];
        compiled(vs.f, in, out, scratch);
    } else {
        run_shader(vs, map.entry, in, out);
    }

    Vertex v{};
    for (uint32_t i = 0; i < map.output_count; ++i) {
        const auto &component = map.components[i];
        v.a[component.semantic] = out[component.reg][component.lane];
    }
"""),
        ("            Vec4 attrs[16];", "            Vec4 attrs[16]{};"),
        ("        Vec4 attrs[16];\n        for (uint32_t i", "        Vec4 attrs[16]{};\n        for (uint32_t i"),
        ("    auto index_at = [&](uint32_t i) {\n        return indexed ? (wide ? load16(indices + 2 * i) : indices[i])",
         "    auto index_at = [&](const uint8_t *source, uint32_t i) {\n        return indexed ? (wide ? load16(source + 2 * i) : source[i])"),
        (span(pica, "        static std::vector<int32_t> slot;", "        shaded.resize(unique.size());"),
         """        struct IndexList {
            const uint8_t *source = nullptr;
            uint32_t first = 0, last = 0;
            std::vector<uint8_t> bytes;
            std::vector<uint32_t> unique, remapped;
        };
        static IndexList cache[64], scratch;
        static std::vector<int32_t> slot;
        static std::vector<Vertex> shaded;
        const bool cacheable = indexed && n <= 65536;
        const uintptr_t address = reinterpret_cast<uintptr_t>(indices);
        IndexList &list = cacheable ? cache[((address >> 3) ^ (address >> 12) ^ n) & 63] : scratch;
        const size_t bytes = n * size_t(wide ? 2 : 1);
        if (!cacheable || list.source != indices || list.remapped.size() != n || list.bytes.size() != bytes ||
            std::memcmp(list.bytes.data(), indices, bytes)) {
            if (cacheable) {
                list.bytes.assign(indices, indices + bytes);
                list.source = indices;
            }
            list.unique.clear();
            list.remapped.resize(n);
            const uint8_t *source = cacheable ? list.bytes.data() : indices;
            list.first = UINT32_MAX;
            list.last = 0;
            for (uint32_t i = 0; i < n; ++i) {
                uint32_t index = index_at(source, i);
                if (index >= slot.size()) slot.resize(index + 1, -1);
                if (slot[index] < 0) {
                    slot[index] = int32_t(list.unique.size());
                    list.unique.push_back(index);
                    list.first = std::min(list.first, index);
                    list.last = std::max(list.last, index);
                }
                list.remapped[i] = uint32_t(slot[index]);
            }
            for (uint32_t index : list.unique) slot[index] = -1;
        }
        const auto &unique = list.unique;
"""),
        ("        shaded.resize(unique.size());", """        uint32_t topology = (regs[PRIMITIVE_CONFIG] >> 8) & 3;
        const bool indexed_list = gpu::active() && indexed && !deferring && draw_log_state == 0 &&
            (topology == 0 || topology == 3) && assembler.list_count == 0 && n % 3 == 0;
        if (indexed_list) {
            uint32_t semantics[SEMANTIC_COUNT];
            std::fill(std::begin(semantics), std::end(semantics), UINT32_MAX);
            for (uint32_t i = 0; i < map.output_count; ++i) {
                const auto &component = map.components[i];
                semantics[component.semantic] = 4u * component.reg + component.lane;
            }
            gpu::RawVertexInput raw;
#ifdef LGM2_GPU_SPECIALIZED
            static const bool raw_vertices = !std::getenv("LGM2_UNPACK_VERTEX_INPUTS") && !std::getenv("LGM2_CPU_VERTEX")
                && !std::getenv("LGM2_INTERPRET_VERTEX") && !std::getenv("LGM2_GPU_VERTICES");
            if (raw_vertices) raw = loader.raw_input(list.first, list.last, map.input_count);
#endif
            auto draw = gpu::begin_native_vertices(uint32_t(unique.size()), n, map.input_count, semantics, shader_revision, raw);
            if (draw.attributes) {
                if (draw.raw) {
                    if (cacheable) {
                        const uint8_t *snapshot = list.bytes.data();
                        for (uint32_t i = 0; i < n; ++i) draw.indices[i] = index_at(snapshot, i) - list.first;
                    } else {
                        for (uint32_t i = 0; i < n; ++i) draw.indices[i] = unique[list.remapped[i]] - list.first;
                    }
                } else {
                    std::memcpy(draw.indices, list.remapped.data(), n * sizeof(uint32_t));
                    workers().run(unique.size(), [&](size_t begin, size_t end) {
                        Vec4 attrs[16]{};
                        for (size_t i = begin; i < end; ++i) {
                            loader.read(unique[i], attrs);
                            std::memcpy(draw.attributes + i * map.input_count * 4, attrs, map.input_count * sizeof(Vec4));
                        }
                    });
                }
                time_vertices += std::chrono::duration_cast<std::chrono::nanoseconds>(
                                     std::chrono::steady_clock::now() - t_shade).count();
                vertex_count += n;
                end_draw();
                count_draw(true);
                return;
            }
        }
        const auto compiled = cpu_shader();
        shaded.resize(unique.size());"""),
        ("        for (uint32_t i = 0; i < n; i++) assembler.push(shaded[size_t(slot[index_at(i)])]);",
         """        auto *draw_indices = indexed_list ? gpu::begin_indexed_vertices(shaded.data(), uint32_t(shaded.size()), n)
                                          : nullptr;
        if (draw_indices) {
            std::memcpy(draw_indices, list.remapped.data(), n * sizeof(uint32_t));
        } else {
            for (uint32_t position : list.remapped) assembler.push(shaded[position]);
        }"""),
        ("        for (uint32_t index : unique) slot[index] = -1;\n    } else {", "    } else {"),
        ("            uint32_t index = index_at(i);", "            uint32_t index = index_at(indices, i);"),
        ("        // indexed draws reuse shaded vertices",
         "        const auto compiled = cpu_shader();\n        // indexed draws reuse shaded vertices"),
    ])
    shader = src / "video" / "shader.cpp"
    change(shader, [
        ('#include "log.h"\n', '#include "log.h"\n#include "pica_shader_arithmetic.h"\n'),
        (span(shader, "// 0 * anything", "struct Frame"), ""),
        (span(shader, "    static const Vec4 ones", "    auto evaluate"), ""),
        ("    int32_t addr[3] = {0, 0, 0}; // a0.x, a0.y, aL",
         "    int32_t addr[4] = {}; // constant zero, a0.x, a0.y, aL"),
        ("addr[2] += f.increment;", "addr[3] += f.increment;"),
        ("addr[2] = iu[1];", "addr[3] = iu[1];"),
        (span(shader, "        // arithmetic:", "        // flow control"),
         """        if (op < 0x20 || op >= 0x2E) {
            run_arithmetic(s, pc, ins, in, out, tmp, addr, cond);
            pc++;
            continue;
        }

"""),
    ])
    transfer = src / "video" / "transfer.cpp"
    change(transfer, [
        ("    auto src_offset = [&](uint32_t x, uint32_t y) {",
         """    // The game's padded top-screen transfers repeatedly untile 8-bit color.
    // Horizontal samples are adjacent in Morton order when the first x is even.
    if (!flip && !tiled_both && !input_linear && scale <= 1 && in_fmt <= FB_RGB8 && out_fmt <= FB_RGB8 &&
        in_w == out_w && in_h == out_h && !((in_w | in_h) & 7) &&
        (uintptr_t(src) + uint64_t(in_w) * in_h * ibpp <= uintptr_t(dst) ||
         uintptr_t(dst) + uint64_t(w) * h * obpp <= uintptr_t(src))) {
        const uint32_t in_color = ibpp == 4 ? 1 : 0, out_color = obpp == 4 ? 1 : 0;
        for (uint32_t y = 0; y < h; ++y) {
            uint8_t *row = dst + size_t(y) * w * obpp;
            const uint8_t *tiles = src + size_t(tiled_index(0, y, in_w)) * ibpp;
            for (uint32_t x = 0; x < w; ++x, row += obpp) {
                const uint32_t ix = x << hs;
                const uint8_t *p = tiles + size_t((ix & ~7u) * 8 + morton8(ix, 0)) * ibpp;
                if (out_color) row[0] = in_color ? (scale ? (unsigned(p[0]) + p[ibpp]) >> 1 : p[0]) : 255;
                for (uint32_t c = 0; c < 3; ++c) {
                    const auto offset = c + in_color;
                    row[c + out_color] = scale ? (unsigned(p[offset]) + p[ibpp + offset]) >> 1 : p[offset];
                }
            }
        }
        return;
    }
    auto src_offset = [&](uint32_t x, uint32_t y) {"""),
    ])
    texture = src / "video" / "texture.cpp"
    change(texture, [
        ("""        uint8_t a = 255;
        uint64_t word;
        if (alpha) {
            std::memcpy(&word, sub, 8);
            a = expand4((word >> (4 * (4 * x + y))) & 15);
            sub += 8;
        }
        std::memcpy(&word, sub, 8);
        Rgba c = etc1(word, x, y);
        c.a = a;
        return c;""",
         """        uint64_t color_word, alpha_word = UINT64_MAX;
        if (alpha) std::memcpy(&alpha_word, sub, 8);
        std::memcpy(&color_word, sub + (alpha ? 8 : 0), 8);
        // Adjacent pixels and bilinear samples tend to reuse the same compressed block.
        // Compare the actual bytes so a rewritten guest texture never reuses stale texels.
        struct Block {
            uint64_t color, alpha;
            uint32_t decoded;
            Rgba texels[16];
        };
        thread_local Block blocks[256]{};
        uintptr_t address = reinterpret_cast<uintptr_t>(sub) >> 3;
        Block &block = blocks[(address ^ (address >> 8)) & 255];
        if (block.color != color_word || block.alpha != alpha_word) {
            block.color = color_word;
            block.alpha = alpha_word;
            block.decoded = 0;
        }
        uint32_t index = 4 * x + y;
        uint32_t bit = 1u << index;
        if (!(block.decoded & bit)) {
            Rgba c = etc1(color_word, x, y);
            c.a = expand4((alpha_word >> (4 * index)) & 15);
            block.texels[index] = c;
            block.decoded |= bit;
        }
        return block.texels[index];"""),
        ("    case 7: return ((c % size) + size) % size;",
         """    case 7:
        if ((size & (size - 1)) == 0) return c & (size - 1);
        return ((c % size) + size) % size;"""),
    ])
    filesystem = src / "hle" / "fs.cpp"
    change(filesystem, [
        ('#include "platform.h"\n', '#include "platform.h"\n#include "save_storage.h"\n'),
        ("        if (!write && !create) p = fill_version(a, *p);",
         """        if (!write && !create) p = fill_version(a, *p);
        if (a.id == SAVE_DATA) {
            if (lm2::is_save_format_file(*p)) return ERR_FILE_NOT_FOUND;
            if (write) lm2::backup_save_entry(a.root, *p);
        }"""),
        ("                if (req.id() == 0x0807) fs::remove_all(*p, ec);",
         """                if (a->id == SAVE_DATA) {
                    if (*p == a->root || lm2::is_save_format_file(*p)) {
                        req.reply(1, 0, ERR_UNSUPPORTED);
                        break;
                    }
                    lm2::backup_save_entry(a->root, *p);
                }
                if (req.id() == 0x0807) fs::remove_all(*p, ec);"""),
        (span(filesystem, "            for (auto &e : fs::directory_iterator(*p, ec))", "            // another game's"),
         """            for (auto &e : fs::directory_iterator(*p, ec)) {
                if (a->id == SAVE_DATA && lm2::is_save_format_file(e.path())) continue;
                d->entries.push_back({e.path().filename().string(), e.is_directory(ec), e.is_directory(ec) ? 0 : e.file_size(ec)});
            }
"""),
        (span(filesystem, "        case 0x0845:", "        // Secure values"),
         """        case 0x0845: { // GetFormatInfo
            lm2::SaveFormat format = {512 << 10, 32, 32, 0};
            if (req.arg(0) == SAVE_DATA) {
                auto stored = lm2::read_save_format(save_root());
                if (!stored) {
                    req.reply(1, 0, ERR_NOT_FORMATTED);
                    break;
                }
                format = *stored;
            }
            auto r = req.reply(5, 0);
            for (auto field : format) r.push(field);
            break;
        }
"""),
        (span(filesystem, "        case 0x084C:", "        default:"),
         """        case 0x084C: { // FormatSaveData
            if (req.arg(0) != SAVE_DATA || req.arg(1) != PATH_EMPTY || req.arg(3) > UINT32_MAX / 512) {
                req.reply(1, 0, ERR_UNSUPPORTED);
                break;
            }
            lm2::SaveFormat format = {req.arg(3) * 512, req.arg(4), req.arg(5), req.arg(8) & 1};
            LOG_IPC("fs LM2 format: %#x bytes, %u directories, %u files, duplicate %u",
                    format[0], format[1], format[2], format[3]);
            lm2::format_save(save_root(), format);
            req.reply(1, 0);
            break;
        }
"""),
    ])

    phone_gpu(src)


# The game draws the top screen in two 256x416 halves at twice the vertical resolution and joins
# them with ten transfers and copies. Doing those on the CPU needs two GPU readbacks a frame, which
# stall a phone for longer than the frame lasts. halves.inc joins the images on the GPU instead.
def phone_gpu(src):
    gpu = src / "video" / "gpu" / "gpu.cpp"
    change(gpu, [
        ("bool memory_fill(uint32_t start, uint32_t end, uint32_t value, uint32_t control) {\n",
         '#include "pica_gpu_halves.inc"\n\n'
         "bool memory_fill(uint32_t start, uint32_t end, uint32_t value, uint32_t control) {\n"),
        ("    if (!ok || !size) return;\n    uint32_t p = to_physical(addr);\n",
         "    if (!ok || !size) return;\n    uint32_t p = to_physical(addr);\n    write_back_halves(p, p + size);\n"),
        ("    lcd.erase(addr); // an LCD buffer",
         "    for (auto &[start, frames] : lcd)\n"
         "        if (start == addr || (start > addr && start - addr < size)) frames.latest = -1;\n"
         "    halves_overwritten(p, p + size);\n"
         "    // an LCD buffer"),
        ("void begin_list() {\n", "void begin_list() {\n    limit_queued_frames();\n"),
        # SDL guards a buffer's upload for one kind of use only. One buffer that is both vertex and
        # storage buffer lets shaders read old constants, which a phone's GPU doesn't survive.
        ("std::vector<uint32_t> native_data, batch_indices;\n",
         "std::vector<uint32_t> native_data, batch_indices, packed_vertices;\n"),
        ("void upload_indexed(SDL_GPUCommandBuffer *cmd, SDL_GPUBuffer **data, SDL_GPUBuffer **indices) {\n",
         "void upload_indexed(SDL_GPUCommandBuffer *cmd, SDL_GPUBuffer **data, SDL_GPUBuffer **indices, SDL_GPUBuffer **packed) {\n"),
        ("    const uint32_t index_bytes = uint32_t(batch_indices.size() * sizeof(uint32_t));\n",
         "    const uint32_t index_bytes = uint32_t(batch_indices.size() * sizeof(uint32_t));\n"
         "    const uint32_t packed_bytes = uint32_t(packed_vertices.size() * sizeof(uint32_t));\n"),
        ("SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD, data_bytes + index_bytes, 0}",
         "SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD, data_bytes + index_bytes + packed_bytes, 0}"),
        ("SDL_GPU_BUFFERUSAGE_GRAPHICS_STORAGE_READ | SDL_GPU_BUFFERUSAGE_VERTEX, data_bytes, 0}",
         "SDL_GPU_BUFFERUSAGE_GRAPHICS_STORAGE_READ, data_bytes, 0}"),
        ("    if (data_bytes) *data = SDL_CreateGPUBuffer(dev, &data_info);\n",
         "    if (data_bytes) *data = SDL_CreateGPUBuffer(dev, &data_info);\n"
         "    SDL_GPUBufferCreateInfo packed_info{SDL_GPU_BUFFERUSAGE_VERTEX, packed_bytes, 0};\n"
         "    if (packed_bytes) *packed = SDL_CreateGPUBuffer(dev, &packed_info);\n"),
        ("(data_bytes && !*data) || !*indices)", "(data_bytes && !*data) || (packed_bytes && !*packed) || !*indices)"),
        ("    std::memcpy(mapped + data_bytes, batch_indices.data(), index_bytes);\n",
         "    std::memcpy(mapped + data_bytes, batch_indices.data(), index_bytes);\n"
         "    if (packed_bytes) std::memcpy(mapped + data_bytes + index_bytes, packed_vertices.data(), packed_bytes);\n"),
        ("    SDL_UploadToGPUBuffer(copy, &index_source, &index_dest, false);\n",
         "    SDL_UploadToGPUBuffer(copy, &index_source, &index_dest, false);\n"
         "    SDL_GPUTransferBufferLocation packed_source{transfer, data_bytes + index_bytes};\n"
         "    SDL_GPUBufferRegion packed_dest{*packed, 0, packed_bytes};\n"
         "    if (packed_bytes) SDL_UploadToGPUBuffer(copy, &packed_source, &packed_dest, false);\n"),
        ("        u.attributes[0] = append_native(nullptr, (size_t(raw.bytes) + 15) / 16 * 4);\n"
         "        std::memcpy(native_data.data() + u.attributes[0] / 4, raw.data, raw.bytes);\n",
         "        const size_t begin = packed_vertices.size();\n"
         "        u.attributes[0] = uint32_t(begin * sizeof(uint32_t));\n"
         "        packed_vertices.resize(begin + (size_t(raw.bytes) + 15) / 16 * 4);\n"
         "        std::memcpy(packed_vertices.data() + begin, raw.data, raw.bytes);\n"),
        ("    return {native_data.data() + u.attributes[0] / 4, batch_indices.data()",
         "    return {(use_raw ? packed_vertices : native_data).data() + u.attributes[0] / 4, batch_indices.data()"),
        ("    SDL_GPUBuffer *native_buffer = nullptr, *index_buffer = nullptr;\n"
         "    upload_indexed(cmd, &native_buffer, &index_buffer);\n",
         "    SDL_GPUBuffer *native_buffer = nullptr, *index_buffer = nullptr, *packed_buffer = nullptr;\n"
         "    upload_indexed(cmd, &native_buffer, &index_buffer, &packed_buffer);\n"),
        ("SDL_GPUBufferBinding vb{native_buffer, d.native_uniforms.attributes[0]};",
         "SDL_GPUBufferBinding vb{packed_buffer, d.native_uniforms.attributes[0]};"),
        ("    if (index_buffer) SDL_ReleaseGPUBuffer(dev, index_buffer);\n",
         "    if (index_buffer) SDL_ReleaseGPUBuffer(dev, index_buffer);\n"
         "    if (packed_buffer) SDL_ReleaseGPUBuffer(dev, packed_buffer);\n    packed_vertices.clear();\n"),
        ("void vblank() {\n", "void vblank() {\n    refreshes++;\n"),
        ("bool fit_viewport(DrawRec &d);\n\nvoid begin_list()",
         "bool fit_viewport(DrawRec &d);\nvoid limit_queued_frames();\n\nvoid begin_list()"),
        ("bool native_program_cached = false;\n", "bool native_program_cached = false;\nsize_t native_floats = ~size_t(0); // where native_data has the last constants\n"),
        ("    native_data.clear();\n", "    native_data.clear();\n    native_floats = ~size_t(0);\n"),
        ("    u.program[2] = append_native(vs.f, sizeof(vs.f) / 4);\n",
         "    if (native_floats == ~size_t(0) || std::memcmp(native_data.data() + native_floats / 4, vs.f, sizeof(vs.f)))\n"
         "        native_floats = append_native(vs.f, sizeof(vs.f) / 4);\n"
         "    u.program[2] = uint32_t(native_floats);\n"),
        ("native && vertex_count >= 256)", "native && vertex_count >= NATIVE_VERTICES)"),
    ])
    # A VBlank interrupt is skipped once 0x20 are waiting, as the console does. Otherwise a long stall
    # fills the queue with them, the end of a transfer is dropped and the game waits for it forever.
    change(src / "hle" / "gsp.cpp", [
        ("        if (screen == 0) frames_rendered++;\n",
         "        if (screen == 0) {\n"
         "            frames_rendered++;\n"
         "            lasted[std::min(vblank_count - last_swap, 5u)]++;\n"
         "            last_swap = vblank_count;\n"
         "        }\n"),
        ("    uint32_t frames_rendered = 0;", "    uint32_t vblank_count = 0, last_swap = 0, lasted[6] = {}; // how many refreshes frames stay up\n"
         "    uint32_t frames_rendered = 0;"),
        ("            frames_rendered = 0;\n        }\n",
         "            LOG(\"frames shown for 1, 2, 3, 4, more refreshes: %u %u %u %u %u\", lasted[1], lasted[2], lasted[3], lasted[4],\n"
         "                lasted[5]);\n"
         "            std::fill(std::begin(lasted), std::end(lasted), 0);\n"
         "            frames_rendered = 0;\n        }\n"),
        ("            pica::gpu::vblank();\n", "            vblank_count++;\n            pica::gpu::vblank();\n"),
        ("            if (count >= 0x34) {\n",
         "            if (count >= 0x20 && (irq == PDC0 || irq == PDC1)) {\n"
         "                uint32_t missed;\n"
         "                uint8_t *counter = q + (irq == PDC0 ? 4 : 8);\n"
         "                std::memcpy(&missed, counter, 4);\n"
         "                missed++;\n"
         "                std::memcpy(counter, &missed, 4);\n"
         "                continue;\n"
         "            }\n"
         "            if (count >= 0x34) {\n"),
    ])
    header = src / "video" / "gpu" / "gpu.h"
    change(header, [
        ("// the CPU is about to read [addr", "// steps of joining the top screen's halves: true when the GPU does them\n"
         "bool halves_transfer(uint32_t in, uint32_t out, uint32_t in_dims, uint32_t out_dims, uint32_t flags);\n"
         "bool halves_copy(uint32_t in, uint32_t out, uint32_t size, uint32_t in_line, uint32_t out_line);\n"
         "#ifdef __ANDROID__\n"
         "constexpr uint32_t NATIVE_VERTICES = 4, SHARED_INDEX_DRAW = 6; // shading on a phone's CPU is slow\n"
         "#else\n"
         "constexpr uint32_t NATIVE_VERTICES = 256, SHARED_INDEX_DRAW = 512;\n"
         "#endif\n"
         "// the CPU is about to read [addr"),
    ])
    change(src / "video" / "transfer.cpp", [
        ("    uint32_t in_w = in_dims & 0xFFFF, in_h = in_dims >> 16;\n",
         "    if (gpu::halves_transfer(in, out, in_dims, out_dims, flags)) return;\n"
         "    uint32_t in_w = in_dims & 0xFFFF, in_h = in_dims >> 16;\n"),
        ("    size &= ~15u;\n", "    if (gpu::halves_copy(in, out, size, in_line, out_line)) return;\n    size &= ~15u;\n"),
    ])
    change(src / "video" / "pica.cpp", [
        ("#include <mutex>\n", "#include <mutex>\n#include <array>\n#ifdef __ANDROID__\n#include <sched.h>\n#include <format>\n#include <fstream>\n#endif\n"),
        ("void run_command_list(uint32_t addr, uint32_t size) {\n",
         "#ifdef __ANDROID__\n"
         "// Android leaves this thread on a middling core at a middling clock, though frames wait for it.\n"
         "void use_fastest_core() {\n"
         "    static const bool off = std::getenv(\"LGM2_ANY_CORE\") != nullptr;\n"
         "    thread_local bool done = false;\n"
         "    if (done || off) return;\n"
         "    done = true;\n"
         "    long best = 0;\n"
         "    cpu_set_t fastest;\n"
         "    CPU_ZERO(&fastest);\n"
         "    for (unsigned i = 0; i < std::thread::hardware_concurrency(); ++i) {\n"
         "        long clock = 0;\n"
         "        std::ifstream(std::format(\"/sys/devices/system/cpu/cpu{}/cpufreq/cpuinfo_max_freq\", i)) >> clock;\n"
         "        if (clock > best) best = clock, CPU_ZERO(&fastest);\n"
         "        if (clock && clock == best) CPU_SET(i, &fastest);\n"
         "    }\n"
         "    const int result = best ? sched_setaffinity(0, sizeof fastest, &fastest) : -1;\n"
         "    LOG(\"gpu: graphics thread on the fastest of %u cores: %s\", std::thread::hardware_concurrency(), result ? \"no\" : \"yes\");\n"
         "}\n"
         "#endif\n\n"
         "void run_command_list(uint32_t addr, uint32_t size) {\n"
         "#ifdef __ANDROID__\n"
         "    use_fastest_core();\n"
         "#endif\n"),
        ("    if (n >= 512) {\n", "    if (n >= gpu::SHARED_INDEX_DRAW) {\n"),
        ("static IndexList cache[64], scratch;", "static IndexList cache[256], scratch;"),
        ("            std::vector<uint32_t> unique, remapped;\n        };\n",
         "            std::vector<uint32_t> unique, remapped;\n"
         "            uint64_t serial = 0; // changes with the contents\n"
         "        };\n        static uint64_t serials = 0;\n"),
        ("            list.unique.clear();\n            list.remapped.resize(n);\n",
         "            list.serial = ++serials;\n            list.unique.clear();\n            list.remapped.resize(n);\n"),
        # Most meshes never change and are drawn twice a frame: keep their attributes as floats.
        ("                    workers().run(unique.size(), [&](size_t begin, size_t end) {\n"
         "                        Vec4 attrs[16]{};\n"
         "                        for (size_t i = begin; i < end; ++i) {\n"
         "                            loader.read(unique[i], attrs);\n"
         "                            std::memcpy(draw.attributes",
         "                    struct Unpacked {\n"
         "                        uint64_t serial = 0;\n"
         "                        const uint8_t *data = nullptr;\n"
         "                        uint32_t stride = 0, inputs = 0;\n"
         "                        std::array<uint16_t, 16> formats{};\n"
         "                        std::vector<uint8_t> source;\n"
         "                        std::vector<uint32_t> floats;\n"
         "                    };\n"
         "                    static std::vector<Unpacked> kept(1024);\n"
         "                    const auto interleaved = loader.raw_input(list.first, list.last, map.input_count);\n"
         "                    const size_t words = unique.size() * map.input_count * 4;\n"
         "                    Unpacked *keep = nullptr;\n"
         "                    if (interleaved.data && interleaved.bytes <= 1u << 19) {\n"
         "                        const auto where = reinterpret_cast<uintptr_t>(interleaved.data);\n"
         "                        keep = &kept[((where >> 4) ^ (where >> 14) ^ list.serial * 0x9E3779B1u) & 1023];\n"
         "                        if (keep->serial == list.serial && keep->data == interleaved.data &&\n"
         "                            keep->stride == interleaved.stride && keep->inputs == map.input_count &&\n"
         "                            std::equal(keep->formats.begin(), keep->formats.end(), interleaved.formats) &&\n"
         "                            keep->source.size() == interleaved.bytes &&\n"
         "                            !std::memcmp(keep->source.data(), interleaved.data, interleaved.bytes)) {\n"
         "                            std::memcpy(draw.attributes, keep->floats.data(), words * 4);\n"
         "                            time_vertices += std::chrono::duration_cast<std::chrono::nanoseconds>(\n"
         "                                                 std::chrono::steady_clock::now() - t_shade).count();\n"
         "                            vertex_count += n;\n"
         "                            end_draw();\n"
         "                            count_draw(true);\n"
         "                            return;\n"
         "                        }\n"
         "                        keep->source.assign(interleaved.data, interleaved.data + interleaved.bytes);\n"
         "                    }\n"
         "                    const auto unpack = [&](size_t begin, size_t end) {\n"
         "                        Vec4 attrs[16]{};\n"
         "                        for (size_t i = begin; i < end; ++i) {\n"
         "                            loader.read(unique[i], attrs);\n"
         "                            std::memcpy(draw.attributes"),
        ("                            std::memcpy(draw.attributes + i * map.input_count * 4, attrs, map.input_count * sizeof(Vec4));\n"
         "                        }\n                    });\n",
         "                            std::memcpy(draw.attributes + i * map.input_count * 4, attrs, map.input_count * sizeof(Vec4));\n"
         "                        }\n                    };\n"
         "                    // waking the other cores takes longer than a small mesh\n"
         "                    if (unique.size() < 8192) unpack(0, unique.size());\n"
         "                    else workers().run(unique.size(), unpack);\n"
         "                    if (keep) {\n"
         "                        keep->serial = list.serial, keep->data = interleaved.data;\n"
         "                        keep->stride = interleaved.stride, keep->inputs = map.input_count;\n"
         "                        std::copy_n(interleaved.formats, keep->formats.size(), keep->formats.begin());\n"
         "                        keep->floats.assign(draw.attributes, draw.attributes + words);\n"
         "                    }\n"),
        # Packed vertex attributes hang the Adreno 740 as soon as a story scene starts (device lost).
        ("            static const bool raw_vertices = !std::getenv(\"LGM2_UNPACK_VERTEX_INPUTS\")",
         "#ifdef __ANDROID__\n"
         "            static const bool allowed = std::getenv(\"LGM2_PACKED_VERTEX_INPUTS\") != nullptr;\n"
         "#else\n"
         "            static const bool allowed = true;\n"
         "#endif\n"
         "            static const bool raw_vertices = allowed && !std::getenv(\"LGM2_UNPACK_VERTEX_INPUTS\")"),
        ("(address >> 12) ^ n) & 63]", "(address >> 12) ^ n) & 255]"),
        ("        lanes = int(std::clamp(hw ? hw : 1u, 1u, 8u));\n",
         "        lanes = int(std::clamp(hw ? hw : 1u, 1u, 8u));\n"
         "#ifdef __ANDROID__\n"
         "        lanes = std::min(lanes, 4); // the remaining cores are slow ones everybody would wait for\n"
         "#endif\n"),
        ("        pending.store(lanes - 1, std::memory_order_relaxed);\n",
         "        next_item.store(0, std::memory_order_relaxed);\n"
         "        pending.store(lanes - 1, std::memory_order_relaxed);\n"),
        ("        slice(0, fn, count);\n", "        slice(fn, count);\n"),
        ("            slice(lane, *job, job_count);\n", "            slice(*job, job_count);\n"),
        ("std::thread([this, i] { loop(i); })", "std::thread([this] { loop(); })"),
        ("    void loop(int lane) {\n", "    void loop() {\n"),
        ("    size_t job_count = 0;\n", "    size_t job_count = 0;\n    std::atomic<size_t> next_item{0};\n"),
        (span(src / "video" / "pica.cpp", "    void slice(int lane", "    void loop("),
         "    // Cores differ in speed, so each takes another chunk when it is done with one.\n"
         "    void slice(const std::function<void(size_t, size_t)> &fn, size_t count) {\n"
         "        constexpr size_t chunk = 128;\n"
         "        for (size_t begin; (begin = next_item.fetch_add(chunk, std::memory_order_relaxed)) < count;)\n"
         "            fn(begin, std::min(count, begin + chunk));\n"
         "    }\n"),
    ])
    change(src / "frontend" / "sdl.cpp", [
        ("    static const int START_MS[3] = {25, 50, 100}; // low, normal, high latency\n",
         "#ifdef __ANDROID__\n"
         "    static const int START_MS[3] = {40, 80, 140}; // the device takes larger pieces at a time\n"
         "#else\n"
         "    static const int START_MS[3] = {25, 50, 100}; // low, normal, high latency\n"
         "#endif\n"),
        # Waking the audio hardware can take longer than Android allows, and then the output doesn't
        # open. It can also stop for good later, when another device takes over.
        ("SDL_AudioStream *audio_stream = nullptr;\n",
         "SDL_AudioStream *audio_stream = nullptr;\nfloat audio_gain = 1;\n"),
        ("    audio_stream = SDL_OpenAudioDeviceStream(device, &spec, nullptr, nullptr);\n"
         "    if (!audio_stream) {\n        LOG(\"no audio output (%s)\", SDL_GetError());\n        return;\n    }\n}\n",
         "    // LGM2_AUDIO_FAILURES=<n>: the first n tries fail (testing)\n"
         "    static int fail = std::getenv(\"LGM2_AUDIO_FAILURES\") ? std::atoi(std::getenv(\"LGM2_AUDIO_FAILURES\")) : 0;\n"
         "    SDL_AudioStream *stream = fail-- > 0 ? nullptr : SDL_OpenAudioDeviceStream(device, &spec, nullptr, nullptr);\n"
         "    if (!stream) LOG(\"no audio output (%s)\", SDL_GetError());\n"
         "    else SDL_SetAudioStreamGain(stream, audio_gain);\n"
         "    std::lock_guard lk(audio_lock);\n"
         "    audio_stream = stream;\n"
         "    audio_playing = false;\n"
         "}\n\n"
         "void set_audio_gain(float gain) {\n"
         "    std::lock_guard lk(audio_lock);\n"
         "    audio_gain = gain;\n"
         "    if (audio_stream) SDL_SetAudioStreamGain(audio_stream, gain);\n"
         "}\n\n"
         "#ifdef __ANDROID__\n"
         "std::atomic<bool> in_background{false};\n"
         "std::atomic<uint64_t> audio_stuck_since{0}; // the queue is full since then: nothing plays it\n\n"
         "// Opening can block for a second, so it happens away from the game's threads.\n"
         "void watch_audio() {\n"
         "    for (int failures = 0;;) {\n"
         "        SDL_Delay(250);\n"
         "        in_background.wait(true);\n"
         "        const uint64_t stuck = audio_stuck_since;\n"
         "        SDL_AudioStream *old;\n"
         "        {\n"
         "            std::lock_guard lk(audio_lock);\n"
         "            if (audio_stream && (!stuck || SDL_GetTicks() - stuck < 1500)) {\n"
         "                failures = 0;\n"
         "                continue;\n"
         "            }\n"
         "            old = std::exchange(audio_stream, nullptr);\n"
         "            audio_stuck_since = 0;\n"
         "        }\n"
         "        if (old) SDL_DestroyAudioStream(old);\n"
         "        // the fast path is the one that fails: after two more tries take the ordinary one\n"
         "        if (++failures > 2) SDL_SetHint(SDL_HINT_ANDROID_LOW_LATENCY_AUDIO, \"0\");\n"
         "        if (failures > 4) SDL_Delay(2000);\n"
         "        open_audio();\n"
         "        LOG(\"audio: opened again after %s: %s\", old ? \"it stopped\" : \"a failure\", audio_stream ? \"yes\" : \"no\");\n"
         "    }\n"
         "}\n"
         "#endif\n"),
        ("    if (!audio_stream) return;\n    std::lock_guard lk(audio_lock);\n    int queued = SDL_GetAudioStreamQueued(audio_stream);\n"
         "    if (queued > max_queued_bytes) return;\n",
         "    std::lock_guard lk(audio_lock);\n    if (!audio_stream) return;\n    int queued = SDL_GetAudioStreamQueued(audio_stream);\n"
         "#ifdef __ANDROID__\n"
         "    if (queued <= max_queued_bytes) audio_stuck_since = 0;\n"
         "    else if (!audio_stuck_since) audio_stuck_since = SDL_GetTicks();\n"
         "#endif\n"
         "    if (queued > max_queued_bytes) return;\n"),
        ("    open_audio();\n    if (audio_stream) SDL_SetAudioStreamGain(audio_stream, float(s.volume) / 100.0f);\n",
         "    audio_gain = float(s.volume) / 100.0f;\n    open_audio();\n"
         "#ifdef __ANDROID__\n    std::thread(watch_audio).detach();\n#endif\n"),
        ("                if (s.mute_in_background && audio_stream) SDL_SetAudioStreamGain(audio_stream, 0);\n",
         "                if (s.mute_in_background) set_audio_gain(0);\n"),
        ("                if (audio_stream) SDL_SetAudioStreamGain(audio_stream, float(s.volume) / 100.0f);\n",
         "                set_audio_gain(float(s.volume) / 100.0f);\n"),
        ("#include <mutex>\n", "#include <mutex>\n#include <thread>\n#include <utility>\n"),
        ("    if (audio_playing && queued == 0) { // ran dry: refill before resuming\n"
         "        SDL_PauseAudioStreamDevice(audio_stream);\n        audio_playing = false;\n    }\n",
         "    if (audio_playing && queued == 0) { // ran dry\n"
         "        static const bool report = std::getenv(\"YW2_FPS\") != nullptr;\n"
         "        if (report) LOG(\"audio: ran dry at %llu ms\", static_cast<unsigned long long>(SDL_GetTicks()));\n"
         "#ifdef __ANDROID__\n"
         "        // restarting the device is heard too: refill with silence instead\n"
         "        const std::vector<uint8_t> silence(size_t(std::max(0, start_queued_bytes - frames * 4)) & ~size_t(3));\n"
         "        SDL_PutAudioStreamData(audio_stream, silence.data(), int(silence.size()));\n"
         "#else\n"
         "        SDL_PauseAudioStreamDevice(audio_stream);\n        audio_playing = false;\n"
         "#endif\n    }\n"),
        # An upright phone: the top screen across the window, the touch screen below it, then room
        # for the buttons. The canvas is in the top screen's pixels.
        ("    int first = 0; // drawn first (the large screen in single mode)\n",
         "    int first = 0; // drawn first (the large screen in single mode)\n"
         "    float window_w = 0, window_h = 0, top_inset = 0, low_inset = 0; // window pixels; insets: camera, system bars\n"
         "    float left_inset = 0, right_inset = 0;\n"
         "    bool touch_buttons = true; // drawn, so the screens leave room for them\n"
         "    bool upright() const { return TouchControls::enabled() && window_h > window_w && window_w > 0; }\n"
         "    bool sideways() const { return TouchControls::enabled() && window_w >= window_h && window_h > 0; }\n"),
        ("        LayoutKind kind = s.single_screen && s.smart_layout",
         "        if (upright()) {\n"
         "            w = W[0], h = w * window_h / window_w;\n"
         "            const float top = top_inset * w / window_w, buttons = low_inset * w / window_w + w * 0.75f;\n"
         "            const float bw = std::clamp((h - top - H - buttons) * W[1] / H, W[1] * 0.75f, w);\n"
         "            rect[0] = {0, top, w, H};\n"
         "            rect[1] = {(w - bw) / 2, top + H, bw, bw * H / W[1]};\n"
         "            shown[0] = shown[1] = true;\n"
         "            first = 0;\n"
         "            return;\n"
         "        }\n"
         "        // A phone on its side: the top screen on the left and the touch screen on the right, or\n"
         "        // the other way round. L and R are beside them and the other buttons below.\n"
         "        if (sideways()) {\n"
         "            // Only the buttons need the insets: with a gamepad the screens go from edge to edge.\n"
         "            const float left = touch_buttons ? left_inset : 0, above = touch_buttons ? top_inset : 0;\n"
         "            const float wide = touch_buttons ? window_w - left_inset - right_inset : window_w;\n"
         "            const float high = touch_buttons ? window_h - top_inset - low_inset : window_h, unit = high / 100;\n"
         "            const float side = touch_buttons ? TouchControls::SIDE * unit : 0;\n"
         "            const float strip = touch_buttons ? TouchControls::STRIP * unit : 0;\n"
         "            // the canvas is in the screens' own pixels\n"
         "            const float k = std::min((wide - 2 * side) / (W[0] + W[1]), (high - strip) / H);\n"
         "            w = window_w / k, h = window_h / k;\n"
         "            const float x = (left + (wide - (W[0] + W[1]) * k) / 2) / k;\n"
         "            const float y = (above + (touch_buttons ? 0 : (high - H * k) / 2)) / k;\n"
         "            const int left_one = s.swap_screens ? 1 : 0;\n"
         "            rect[left_one] = {x, y, W[left_one], H};\n"
         "            rect[1 - left_one] = {x + W[left_one], y, W[1 - left_one], H};\n"
         "            shown[0] = shown[1] = true;\n"
         "            first = 0;\n"
         "            return;\n"
         "        }\n"
         "        LayoutKind kind = s.single_screen && s.smart_layout"),
        ("struct Layout {\n    float top_width", "SDL_FRect touch_area(SDL_Window *window);\n\nstruct Layout {\n    float top_width"),
        ("        float old_h = layout.h;\n        layout.update();\n",
         "        float old_h = layout.h;\n        measure();\n        layout.update();\n"),
        ("    auto relayout = [&] {\n",
         "    auto measure = [&] {\n"
         "        int width = 0, height = 0;\n"
         "        SDL_GetWindowSizeInPixels(window, &width, &height);\n"
         "        const SDL_FRect area = touch_area(window);\n"
         "        layout.window_w = float(width), layout.window_h = float(height);\n"
         "        layout.top_inset = area.y, layout.low_inset = float(height) - area.y - area.h;\n"
         "        layout.left_inset = area.x, layout.right_inset = float(width) - area.x - area.w;\n"
         "    };\n"
         "    auto relayout = [&] {\n"),
        ("        if (old_h != layout.h && !(", "        if (old_h != layout.h && !TouchControls::enabled() && !("),
        ("pads.push_back(g);\n                break;\n",
         "pads.push_back(g);\n"
         "                layout.touch_buttons = pads.empty();\n"
         "                if (TouchControls::enabled()) relayout();\n"
         "                break;\n"),
        ("                    SDL_CloseGamepad(g);\n                    return true;\n                });\n",
         "                    SDL_CloseGamepad(g);\n                    return true;\n                });\n"
         "                layout.touch_buttons = pads.empty();\n"
         "                if (TouchControls::enabled()) relayout();\n"),
        ("            case SDL_EVENT_WINDOW_FOCUS_LOST:\n",
         "            case SDL_EVENT_WINDOW_PIXEL_SIZE_CHANGED:\n"
         "            case SDL_EVENT_WINDOW_SAFE_AREA_CHANGED:\n"
         "                if (TouchControls::enabled()) relayout(); // the phone was turned\n"
         "                break;\n"
         "            case SDL_EVENT_WINDOW_FOCUS_LOST:\n"),
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    prepare(arguments.upstream, arguments.output)
