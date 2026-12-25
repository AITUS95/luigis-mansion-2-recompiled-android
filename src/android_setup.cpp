#include "android_setup.h"

#include "dump.h"
#include "log.h"

#include <SDL3/SDL.h>

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <vector>

namespace lm2 {
namespace {
namespace fs = std::filesystem;
constexpr uint64_t europe_title = 0x0004000000076500;

struct Picked {
    std::mutex lock;
    std::atomic<bool> done{false};
    std::string uri, error;
};

void SDLCALL on_picked(void *user, const char *const *files, int) {
    auto &picked = *static_cast<Picked *>(user);
    {
        std::lock_guard guard(picked.lock);
        if (!files) picked.error = SDL_GetError();
        else if (*files) picked.uri = *files;
    }
    picked.done = true;
}

void draw_status(SDL_Renderer *renderer, const std::string &line, float progress) {
    int width = 0, height = 0;
    SDL_GetCurrentRenderOutputSize(renderer, &width, &height);
    SDL_SetRenderDrawColor(renderer, 12, 20, 16, 255);
    SDL_RenderClear(renderer);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);
    const float scale = std::max(1.0f, float(height) / 300);
    SDL_SetRenderScale(renderer, scale, scale);
    SDL_RenderDebugText(renderer, (float(width) / scale - float(line.size()) * 8) / 2, float(height) / scale / 2 - 16,
                        line.c_str());
    SDL_SetRenderScale(renderer, 1, 1);
    SDL_FRect bar{float(width) * 0.2f, float(height) * 0.55f, float(width) * 0.6f * progress, float(height) * 0.03f};
    SDL_RenderFillRect(renderer, &bar);
    SDL_RenderPresent(renderer);
}

// Empty on success, otherwise why the file can't be used.
std::string import(SDL_Renderer *renderer, const std::string &uri, const fs::path &target) {
    SDL_IOStream *in = SDL_IOFromFile(uri.c_str(), "rb");
    if (!in) return std::string("Cannot open the file: ") + SDL_GetError();
    const Sint64 total = SDL_GetIOSize(in);
    auto pending = target;
    pending += ".partial";
    std::error_code error;
    {
        std::ofstream out(pending, std::ios::binary | std::ios::trunc);
        std::vector<char> buffer(4 << 20);
        Sint64 copied = 0;
        while (const size_t count = SDL_ReadIO(in, buffer.data(), buffer.size())) {
            out.write(buffer.data(), std::streamsize(count));
            if (!out) break;
            copied += Sint64(count);
            SDL_PumpEvents();
            draw_status(renderer, "Copying the game...", total > 0 ? float(double(copied) / double(total)) : 0);
        }
        const bool complete = SDL_GetIOStatus(in) == SDL_IO_STATUS_EOF && (total <= 0 || copied == total);
        SDL_CloseIO(in);
        out.close();
        if (!out || !complete) {
            fs::remove(pending, error);
            return "The copy failed. Check the free space on the phone.";
        }
    }
    if (peek_program_id(pending) != europe_title) {
        fs::remove(pending, error);
        return "This is not a decrypted European image of the game (CTR-P-AGGP).";
    }
    fs::rename(pending, target, error);
    return error ? "Cannot store the game: " + error.message() : std::string();
}

void ask_for_cartridge(const fs::path &target) {
    SDL_Window *window = nullptr;
    SDL_Renderer *renderer = nullptr;
    if (!SDL_CreateWindowAndRenderer("Luigi's Mansion 2", 1280, 720, SDL_WINDOW_FULLSCREEN, &window, &renderer))
        fatal("Cannot create the setup window: %s", SDL_GetError());
    while (!fs::is_regular_file(target)) {
        draw_status(renderer, "Choose your LM2-EUR.cxi", 0);
        SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_INFORMATION, "Luigi's Mansion 2",
                                 "Choose the LM2-EUR.cxi made from your own European cartridge. "
                                 "It is copied into the app once.", window);
        Picked picked;
        SDL_ShowOpenFileDialog(on_picked, &picked, window, nullptr, 0, nullptr, false);
        while (!picked.done) {
            SDL_Event event;
            while (SDL_PollEvent(&event))
                if (event.type == SDL_EVENT_QUIT) std::_Exit(0);
            draw_status(renderer, "Choose your LM2-EUR.cxi", 0);
            SDL_Delay(16);
        }
        std::string problem;
        {
            std::lock_guard guard(picked.lock);
            problem = !picked.error.empty() ? picked.error
                      : picked.uri.empty()  ? "No file was chosen."
                                            : import(renderer, picked.uri, target);
        }
        if (problem.empty()) break;
        LOG("setup: %s", problem.c_str());
        const SDL_MessageBoxButtonData buttons[] = {{SDL_MESSAGEBOX_BUTTON_ESCAPEKEY_DEFAULT, 0, "Quit"},
                                                    {SDL_MESSAGEBOX_BUTTON_RETURNKEY_DEFAULT, 1, "Try again"}};
        const SDL_MessageBoxData box{SDL_MESSAGEBOX_ERROR, window, "Luigi's Mansion 2", problem.c_str(), 2, buttons, nullptr};
        int choice = 0;
        if (!SDL_ShowMessageBox(&box, &choice) || choice != 1) std::_Exit(0);
    }
    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
}

void unpack_font(const fs::path &target) {
    size_t size = 0;
    void *data = SDL_LoadFile("shared-font.bcfnt", &size); // from the APK's assets
    if (!data) {
        LOG("setup: this APK has no shared font: %s", SDL_GetError());
        return;
    }
    std::ofstream(target, std::ios::binary | std::ios::trunc).write(static_cast<const char *>(data), std::streamsize(size));
    SDL_free(data);
}

// First start: one large screen with the other as a small map, in the phone's language.
void write_default_settings(const fs::path &file) {
    if (fs::exists(file)) return;
    int language = 1;
    if (SDL_Locale **locales = SDL_GetPreferredLocales(nullptr)) {
        static constexpr const char *codes[] = {"en", "fr", "de", "it", "es"};
        for (int i = 0; locales[0] && i < 5; ++i)
            if (!std::strcmp(locales[0]->language, codes[i])) language = i + 1;
        SDL_free(locales);
    }
    std::ofstream out(file);
    out << "single_screen=1\nfullscreen=1\nmute_in_background=1\nlanguage=" << language << "\n";
    for (const char *scene : {"other", "field", "scene", "menu", "battle", "dual"})
        out << "layout.lm2." << scene << "=minimap\n";
}
// For measurements over adb: KEY=VALUE lines in debug.env next to the log set the runtime's
// diagnostic variables, such as YW2_FPS=1. LGM2_DATA_DIR=test keeps such a run away from the saves.
void load_debug_environment(const fs::path &file) {
    std::ifstream in(file);
    for (std::string line; std::getline(in, line);)
        if (const size_t at = line.find('='); at != std::string::npos && at > 0 && line[0] != '#')
            setenv(line.substr(0, at).c_str(), line.c_str() + at + 1, 1);
}
} // namespace

std::string prepare_android() {
    const char *internal = SDL_GetAndroidInternalStoragePath();
    if (!internal) fatal("No internal storage: %s", SDL_GetError());
    const char *external = SDL_GetAndroidExternalStoragePath();
    const fs::path shared = external ? external : internal;
    load_debug_environment(shared / "debug.env");
    const char *data = std::getenv("LGM2_DATA_DIR");
    const fs::path saves = data ? shared / data : fs::path(internal) / "userdata";
    // Android discards stderr. Keep the last run's log where a file manager or adb can reach it.
    if (std::freopen((shared / "log.txt").c_str(), "w", stderr)) std::setvbuf(stderr, nullptr, _IOLBF, 0);
    std::error_code error;
    fs::create_directories(saves, error);
    if (error) fatal("Cannot create the save folder: %s", error.message().c_str());
    setenv("LGM2_DATA_DIR", saves.c_str(), 1);
    fs::create_directories(saves / "shader-cache", error);
    setenv("LGM2_PIPELINE_CACHE", (saves / "shader-cache/pipelines.bin").c_str(), 1);
    const fs::path font = fs::path(internal) / "shared-font.bcfnt";
    unpack_font(font);
    setenv("LGM2_SHARED_FONT", font.c_str(), 1);
    write_default_settings(saves / "settings.ini");

    const char *orientations = std::getenv("LGM2_ORIENTATIONS");
    SDL_SetHint(SDL_HINT_ORIENTATIONS, orientations ? orientations : "LandscapeLeft LandscapeRight Portrait");
    SDL_SetHint(SDL_HINT_ANDROID_TRAP_BACK_BUTTON, "1");
    const fs::path cartridge = shared / "LM2-EUR.cxi";
    if (!fs::is_regular_file(cartridge)) {
        if (!SDL_Init(SDL_INIT_VIDEO)) fatal("SDL initialization failed: %s", SDL_GetError());
        ask_for_cartridge(cartridge);
    }
    return cartridge.string();
}
} // namespace lm2
