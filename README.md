<p align="center">
  <img src="docs/images/android-portrait.jpg" width="320" alt="The title screen on an upright Android phone: top screen above, touch screen below, on-screen buttons underneath">
</p>

# Luigi’s Mansion 2 Recompiled for Android

An experimental community port of **Luigi’s Mansion 2** to 64-bit ARM Android phones. It translates the ARM and Thumb code of the European 3DS release (`CTR-P-AGGP`) into native code and loads the assets from your own copy of the cartridge.

This is a fork of [Okxmir/luigis-mansion-2-recompiled](https://github.com/Okxmir/luigis-mansion-2-recompiled), which created the port for Windows and Linux x64. Those builds are still here. The fork adds Android and ARM64.

**No game files are included.** There is no ready-made APK to download, because an APK contains code generated from the cartridge. You build it on your PC from your own cartridge image and keep it to yourself.

## What the Android version offers

- Upright play with the top screen above, the touch screen below it, and the buttons underneath, or landscape play with the top screen on the left and the touch screen on the right
- On-screen buttons, a Circle Pad, and direct touch on the game’s bottom screen
- Vulkan rendering at an even 30 frames per second in the scenes tested on a Galaxy S23 Ultra
- Gamepads recognized by SDL
- English, French, German, Italian, or Spanish, following the phone’s language

Testing covers the opening up to the garden of mission A-1, on one phone. Later missions, multiplayer, and other phones are untested. See the [test results](PROGRESS.md#arm64-and-android).

## Get started on Android

You need:

- An ARM64 phone with Android 9 or newer and Vulkan 1.1
- An x86-64 Linux PC for the build
- A decrypted image of your own European cartridge, or an encrypted one with your key file

1. Download the Android build kit from [Releases](https://github.com/AITUS95/luigis-mansion-2-recompiled-android/releases), or clone this repository.
2. Install the tools listed in the [Android build guide](BUILD.md#building-for-android-experimental).
3. Build the APK, install it, and copy the game image to the phone.

   ```bash
   bash scripts/build_android.sh --cartridge "/path/to/LM2-EUR.3ds"
   "$ANDROID_HOME/platform-tools/adb" install -r dist/android/LuigisMansion2.apk
   "$ANDROID_HOME/platform-tools/adb" push dist/android/LM2-EUR.cxi /sdcard/Download/
   ```

4. Open **Luigi's Mansion 2** and choose `LM2-EUR.cxi` when it asks.

The [Android guide](docs/ANDROID.md) covers the controls, saves, updates, and troubleshooting.

## Windows and Linux

Build the project for [Windows](BUILD.md#building-for-windows-x64) or [Linux](BUILD.md#building-for-linux-x64) from your own cartridge image. Desktop measurements are in the [test results](PROGRESS.md).

Click **Controls** in the game window or press **F4** to change the bindings. Select **Save** to keep them for the next launch. The table shows the defaults.

| 3DS control | AZERTY keyboard | Xbox controller | PlayStation controller |
| --- | --- | --- | --- |
| Circle Pad | ZQSD | Left stick | Left stick |
| A / B / X / Y | K / J / I / U | B / A / Y / X | Circle / Cross / Triangle / Square |
| L / R | Left Shift / E | LB / RB | L1 / R1 |
| Start / Select | Enter / Backspace | Menu / View | Options / Share or Create |
| Touch screen | Click the bottom screen | Move the right stick and press it to touch | Move the right stick and press R3 to touch |

In single-screen mode, click the left stick or press Tab to swap screens.

On Windows, save files are stored in `dist/userdata/games/0004000000076500/save`. The program keeps earlier versions in `save-backups`.

## Documentation

- [Android guide](docs/ANDROID.md): installing, playing, and troubleshooting on a phone
- [Build guide](BUILD.md): Android, Linux, and Windows builds, settings, and releases
- [Port status](PROGRESS.md): what has been tested and measured
- [Changelog](CHANGELOG.md): changes in this fork

## Contributing

Bug reports and code contributions are welcome. For a gameplay issue, include the mission or screen, your phone or PC and its operating system, and steps to reproduce it. On Android, attach the [log](docs/ANDROID.md#reporting-a-problem). Never attach game data, APKs, keys, or save files.

The tools store generated code, extracted files, and test outputs in local folders such as `extracted/`, `generated/`, `build/`, and `logs/`. Git ignores them.

The original project has a [Discord server](https://discord.gg/4DcKGJT4aW).

## Credits and license

The port was created by [Okxmir](https://github.com/Okxmir/luigis-mansion-2-recompiled) and contributors and runs on the Clockwork runtime.

[MIT license for the port](LICENSE) · [Clockwork license](licenses/Clockwork.txt)

This is an unofficial fan project, not affiliated with or endorsed by Nintendo. Luigi’s Mansion and Nintendo are trademarks of Nintendo.
