# Changelog

Changes made in this fork. For versions up to 1.0.6, see the [original project's releases](https://github.com/Okxmir/luigis-mansion-2-recompiled/releases).

## 1.1.0

### Added

- An Android port for ARM64 phones with Vulkan 1.1 and Android 9 or newer
- On-screen buttons, a Circle Pad, and touch input on the game's bottom screen
- An upright layout with both screens above the buttons
- ARM64 support in the runtime, tested on Linux ARM64 in CI
- An Android guide and an Android build kit in each release

### Improved on Android

- The game runs at an even 30 frames per second in the tested scenes. The file selection screen ran at about 8 before.
- A larger audio buffer, refilled without restarting the audio device, removed the interruptions counted in tests.
- Shaders and Vulkan pipelines are kept between starts.

### Fixed

- A crash when the first guest thread started on Android
- A permanent freeze after a long pause, caused by a full graphics interrupt queue
- A driver crash on the Adreno 740 at the start of the story
