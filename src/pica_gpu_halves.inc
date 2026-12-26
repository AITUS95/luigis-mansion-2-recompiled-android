// The top screen, joined on the GPU. Included by the runtime's gpu.cpp.
//
// Every frame the game renders the left and right 240 of 480 rows into the same 256x416 target and,
// after each, runs the transfers below to average pairs of rows and put both results next to each
// other in the LCD framebuffer. The GPU keeps all 480 rows: the window shows the extra detail.
// Guest memory gets the picture only when something reads it (write_back_halves).
//
// Some screens, such as the mission selection, are drawn for stereo 3D instead: once for each eye with
// 240 rows, and each picture goes straight to its own framebuffer (whole_view).

struct HalvesStep {
    bool copy;
    uint32_t in, out, a, b, c; // transfer: input size, output size, flags; copy: bytes, input and output line
};
// Addresses are relative: C the color target, S the scratch buffer, T the strip kept between the
// halves, F the framebuffer.
enum : uint32_t { AT_C = 0x10000000, AT_S = 0x20000000, AT_T = 0x30000000, AT_F = 0x40000000 };
constexpr uint32_t HALF_DIMS = 416u << 16 | 256, NARROW_DIMS = 416u << 16 | 128;
constexpr HalvesStep HALVES[] = {
    {false, AT_C, AT_S, HALF_DIMS, HALF_DIMS, 0x01011000},
    {true, AT_S, AT_F, 0x22200, 0x00030015, 0x001B0015},
    {false, AT_C, AT_S, HALF_DIMS, HALF_DIMS, 0x01010000},
    {true, AT_S + 0x1C0, AT_T, 0x6800, 0x001C0004, 0x00000004},
    {false, AT_C, AT_S, HALF_DIMS, HALF_DIMS, 0x01010000},
    {true, AT_T, AT_C, 0x3400, 0x00020002, 0x001E0002},
    {true, AT_S, AT_C + 0x20, 0x30C00, 0x0002001E, 0x0002001E},
    {false, AT_C, AT_S, NARROW_DIMS, NARROW_DIMS, 0x00000002},
    {false, AT_S, AT_C, NARROW_DIMS, NARROW_DIMS, 0x00001000},
    {true, AT_C, AT_F + 0x150, 0x27000, 0x00000018, 0x00180018},
};
constexpr uint32_t FRAME_OFFSET = 16 * 768, FRAME_LINE = 768; // the LCD skips the first 16 columns

struct Halves {
    size_t step = 0;
    uint32_t base[5] = {}; // C, S, T, F by the top digit of the constants above
    bool learned = false;  // the CPU has gone through all steps once: the next frame may skip them
    bool on_gpu = false;
    SDL_GPUTexture *target = nullptr;
    int w = 0, h = 0, slot = -1;
} halves;
std::map<uint32_t, SDL_GPUTexture *> unwritten; // framebuffers (physical) whose guest memory is old
std::deque<SDL_GPUFence *> queued_frames;
std::atomic<uint32_t> refreshes{0};
uint32_t views = 0; // of whole_view since the bottom screen was last done
bool frame_drawn = false; // the next command list belongs to a new frame

Surface *halves_source() {
    const uint32_t p = to_physical(halves.base[1]);
    for (auto &s : surfaces)
        if (!s->depth && s->addr == p && s->width == 256 && s->height == 416 && !s->margin && !s->reload) return s.get();
    return nullptr;
}

enum HalvesPart { FIRST_HALF = 2, SECOND_HALF = 3, WHOLE = 4 }; // as in pica_lcd_blit.hlsl

void draw_part(HalvesPart part, bool ends_frame) {
    flush();
    Surface *s = halves_source();
    if (!s || !halves.target) return;
    s->last_used = use_clock;
    SDL_GPUCommandBuffer *cmd = SDL_AcquireGPUCommandBuffer(dev);
    if (!cmd) fatal("GPU frame command buffer: %s", SDL_GetError());
    SDL_GPUColorTargetInfo ct{};
    ct.texture = halves.target;
    ct.load_op = part == SECOND_HALF ? SDL_GPU_LOADOP_LOAD : SDL_GPU_LOADOP_CLEAR;
    ct.store_op = SDL_GPU_STOREOP_STORE;
    SDL_GPURenderPass *pass = SDL_BeginGPURenderPass(cmd, &ct, 1, nullptr);
    SDL_BindGPUGraphicsPipeline(pass, blit_pipeline);
    const SDL_Rect area{0, part == FIRST_HALF ? halves.h / 2 : 0, halves.w, part == WHOLE ? halves.h : halves.h / 2};
    SDL_SetGPUScissor(pass, &area);
    SDL_GPUTextureSamplerBinding source{s->tex, linear_clamp};
    SDL_BindGPUFragmentSamplers(pass, 0, &source, 1);
    BlitUniforms u{{float(halves.w), float(halves.h), 0, 0}, {int32_t(part), 0, 0, 0}};
    SDL_PushGPUFragmentUniformData(cmd, 0, &u, sizeof u);
    SDL_DrawGPUPrimitives(pass, 3, 1, 0, 0);
    SDL_EndGPURenderPass(pass);
    if (!ends_frame) {
        SDL_SubmitGPUCommandBuffer(cmd);
        return;
    }
    if (SDL_GPUFence *fence = SDL_SubmitGPUCommandBufferAndAcquireFence(cmd)) queued_frames.push_back(fence);
    use_clock++;
    frame_drawn = true;
}

void open_halves_frame() {
    int margin, scale;
    requested_enhancement(&margin, &scale);
    halves.w = 800 * scale, halves.h = 480 * scale;
    SDL_LockMutex(lcd_lock);
    LcdFrames &f = lcd[halves.base[4] + FRAME_OFFSET];
    if (f.w != halves.w || f.h != halves.h) {
        for (auto *t : f.tex)
            if (t) SDL_ReleaseGPUTexture(dev, t);
        for (auto *&t : f.tex)
            t = make_texture(uint32_t(halves.w), uint32_t(halves.h), SDL_GPU_TEXTUREFORMAT_R8G8B8A8_UNORM,
                             SDL_GPU_TEXTUREUSAGE_COLOR_TARGET | SDL_GPU_TEXTUREUSAGE_SAMPLER);
        f.w = halves.w, f.h = halves.h, f.latest = -1;
    }
    halves.slot = f.next;
    f.next = (f.next + 1) % 3;
    halves.target = f.tex[halves.slot];
    SDL_UnlockMutex(lcd_lock);
}

void close_halves_frame() {
    SDL_LockMutex(lcd_lock);
    auto it = lcd.find(halves.base[4] + FRAME_OFFSET);
    if (it != lcd.end() && it->second.tex[halves.slot] == halves.target) {
        it->second.latest = halves.slot;
        unwritten[to_physical(halves.base[4])] = halves.target;
    }
    SDL_UnlockMutex(lcd_lock);
}

// One transfer or copy; true if the CPU needn't do it.
bool halves_step(bool copy, uint32_t in, uint32_t out, uint32_t a, uint32_t b, uint32_t c) {
    static const bool off = std::getenv("LGM2_CPU_HALVES") != nullptr;
    if (!ok || off || interp_on || interp_wanted || !quantized_lcd) return false;
    auto matches = [&](const HalvesStep &s) {
        if (s.copy != copy || s.a != a || s.b != b || s.c != c) return false;
        for (auto [address, expected] : {std::pair{in, s.in}, std::pair{out, s.out}}) {
            uint32_t &base = halves.base[expected >> 28];
            if (!base) base = address - (expected & 0xFFFFFFF);
            if (base + (expected & 0xFFFFFFF) != address) return false;
        }
        return true;
    };
    if (halves.step == 0) std::memset(halves.base, 0, sizeof halves.base);
    if (!matches(HALVES[halves.step])) {
        if (halves.step) {
            static int reports = 0;
            if (reports++ < 8)
                LOG("gpu: top screen step %zu was %s %08x -> %08x %#x %#x %#x", halves.step, copy ? "copy" : "transfer",
                    in, out, a, b, c);
            halves.learned = halves.on_gpu = false;
            halves.step = 0;
            std::memset(halves.base, 0, sizeof halves.base);
            if (!matches(HALVES[0])) return false;
        } else {
            return false;
        }
    }
    const size_t step = halves.step;
    if (step == 0) {
        flush();
        halves.on_gpu = halves.learned && halves_source();
    }
    if (halves.on_gpu) {
        if (step == 1) open_halves_frame(), draw_part(FIRST_HALF, false);
        if (step == 4) draw_part(SECOND_HALF, true);
        if (step == std::size(HALVES) - 1) close_halves_frame();
    }
    const bool done = halves.on_gpu;
    if (++halves.step == std::size(HALVES)) {
        if (!halves.learned) LOG("gpu: joining the top screen's halves on the GPU");
        halves.step = 0, halves.learned = true, halves.on_gpu = false;
    }
    return done;
}

// One eye's picture, from its target straight to a framebuffer; true if the CPU needn't do it.
bool whole_view(uint32_t in, uint32_t out, uint32_t in_dims, uint32_t out_dims, uint32_t flags) {
    static const bool off = std::getenv("LGM2_CPU_HALVES") != nullptr;
    if (!ok || off || interp_on || interp_wanted || !quantized_lcd || halves.step) return false;
    if (in_dims != HALF_DIMS || out_dims != HALF_DIMS || flags != 0x00011000) return false;
    halves.base[1] = in, halves.base[4] = out;
    if (!halves_source()) return false;
    const bool second = ++views % 2 == 0;
    static bool reported = false;
    if (!reported) LOG("gpu: showing stereo pictures without the CPU"), reported = true;
    open_halves_frame();
    draw_part(WHOLE, second);
    close_halves_frame();
    return true;
}

// Guest memory at [begin, end) gets new contents: whatever picture was due there is obsolete.
void halves_overwritten(uint32_t begin, uint32_t end) {
    std::erase_if(unwritten, [&](const auto &e) { return begin < e.first + 416 * FRAME_LINE && e.first < end; });
}

// Something reads guest memory at [begin, end), such as a texture made from the last picture.
void write_back_halves(uint32_t begin, uint32_t end) {
    for (auto it = unwritten.begin(); it != unwritten.end();) {
        const uint32_t base = it->first;
        if (begin >= base + 416 * FRAME_LINE || base >= end) {
            ++it;
            continue;
        }
        SDL_GPUTexture *picture = it->second;
        it = unwritten.erase(it);
        uint8_t *guest = phys(base, 416 * FRAME_LINE);
        if (!guest) continue;
        readbacks++;
        int margin, scale;
        requested_enhancement(&margin, &scale);
        SDL_GPUTexture *small = make_texture(400, 240, SDL_GPU_TEXTUREFORMAT_R8G8B8A8_UNORM,
                                             SDL_GPU_TEXTUREUSAGE_SAMPLER | SDL_GPU_TEXTUREUSAGE_COLOR_TARGET);
        SDL_GPUTransferBufferCreateInfo info{SDL_GPU_TRANSFERBUFFERUSAGE_DOWNLOAD, 400 * 240 * 4, 0};
        SDL_GPUTransferBuffer *buffer = SDL_CreateGPUTransferBuffer(dev, &info);
        SDL_GPUCommandBuffer *cmd = SDL_AcquireGPUCommandBuffer(dev);
        if (!buffer || !cmd) fatal("GPU frame readback: %s", SDL_GetError());
        SDL_GPUBlitInfo blit{};
        blit.source.texture = picture, blit.source.w = uint32_t(800 * scale), blit.source.h = uint32_t(480 * scale);
        blit.destination.texture = small, blit.destination.w = 400, blit.destination.h = 240;
        blit.load_op = SDL_GPU_LOADOP_DONT_CARE, blit.filter = SDL_GPU_FILTER_LINEAR;
        SDL_BlitGPUTexture(cmd, &blit);
        SDL_GPUCopyPass *pass = SDL_BeginGPUCopyPass(cmd);
        SDL_GPUTextureRegion region{};
        region.texture = small, region.w = 400, region.h = 240, region.d = 1;
        SDL_GPUTextureTransferInfo to{buffer, 0, 400, 240};
        SDL_DownloadFromGPUTexture(pass, &region, &to);
        SDL_EndGPUCopyPass(pass);
        SDL_GPUFence *fence = SDL_SubmitGPUCommandBufferAndAcquireFence(cmd);
        if (!fence || !SDL_WaitForGPUFences(dev, true, &fence, 1)) fatal("GPU frame readback: %s", SDL_GetError());
        SDL_ReleaseGPUFence(dev, fence);
        const auto *rgba = static_cast<const uint8_t *>(SDL_MapGPUTransferBuffer(dev, buffer, false));
        if (!rgba) fatal("GPU frame readback: %s", SDL_GetError());
        for (uint32_t x = 0; x < 400; ++x)
            for (uint32_t y = 0; y < 240; ++y) {
                const uint8_t *p = rgba + ((239 - y) * 400 + x) * 4;
                fb_encode(FB_RGB8, {p[0], p[1], p[2], 255}, guest + (16 + x) * FRAME_LINE + y * 3);
            }
        SDL_UnmapGPUTransferBuffer(dev, buffer);
        SDL_ReleaseGPUTransferBuffer(dev, buffer);
        SDL_ReleaseGPUTexture(dev, small);
    }
}

// Without readbacks nothing else keeps the game from preparing frames faster than the GPU draws them.
// Called where the emulated kernel isn't locked, so sound keeps going during the wait.
void limit_queued_frames() {
    while (queued_frames.size() > 2) {
        SDL_WaitForGPUFences(dev, true, &queued_frames.front(), 1);
        SDL_ReleaseGPUFence(dev, queued_frames.front());
        queued_frames.pop_front();
    }
#ifdef __ANDROID__
    // A phone draws 35 to 50 frames a second in the game's 3D scenes. Shown at 60 Hz some of those
    // last one refresh and some two, which looks like stutter. Start a frame every second refresh
    // instead: an even 30.
    static const bool uncapped = std::getenv("LGM2_UNCAPPED") != nullptr;
    static uint32_t started = 0;
    if (!frame_drawn || uncapped) return;
    frame_drawn = false;
    for (int waited = 0; refreshes - started < 2 && waited < 80; ++waited) SDL_DelayNS(500'000);
    // On time or a little late: keep the rhythm. Far behind: begin a new one.
    started = refreshes - started < 4 ? started + 2 : refreshes.load();
#endif
}

bool halves_transfer(uint32_t in, uint32_t out, uint32_t in_dims, uint32_t out_dims, uint32_t flags) {
    if (whole_view(in, out, in_dims, out_dims, flags)) return true;
    if ((in_dims >> 16) == 320) { // the bottom screen comes after both views
        if (views % 2) frame_drawn = true; // only one this time
        views = 0;
    }
    return halves_step(false, in, out, in_dims, out_dims, flags);
}
bool halves_copy(uint32_t in, uint32_t out, uint32_t size, uint32_t in_line, uint32_t out_line) {
    return halves_step(true, in, out, size, in_line, out_line);
}
