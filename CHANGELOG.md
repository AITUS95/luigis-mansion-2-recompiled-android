# Changelog

Changes made in this fork. For versions up to 1.0.6, see the [original project's releases](https://github.com/Okxmir/luigis-mansion-2-recompiled/releases).

## 1.2.0

### Changed on Android

- In landscape the top screen is on the left and the touch screen on the right, with no button over either. `<>` swaps the sides.
- With a gamepad connected in landscape, the two screens go from edge to edge and nothing else is shown.
- The app is called Luigi's Mansion 2 and has its own icon.

### Fixed on Android

- The game sometimes started without sound, because Android failed to open the audio output. The app now tries again, also when the output stops later.
- The mission selection ran at about 14 frames per second. It now keeps 30 like the other scenes.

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
