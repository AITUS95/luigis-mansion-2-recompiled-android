# Playing on Android

This guide starts once you have built the APK. For that part, see [Building for Android](../BUILD.md#building-for-android-experimental).

## Install

1. On the phone, turn on USB debugging in the developer options and connect the phone to the PC.
2. Install the APK and copy the game image.

   ```bash
   "$ANDROID_HOME/platform-tools/adb" install -r dist/android/LuigisMansion2.apk
   "$ANDROID_HOME/platform-tools/adb" push dist/android/LM2-EUR.cxi /sdcard/Download/
   ```

3. Open **LM2 Recompiled** and choose `LM2-EUR.cxi` in Downloads.

The app copies the image into its own folder, which takes about 850 MB. You can then delete the copy in Downloads. The app accepts only a decrypted `.cxi` of the European release. The build script creates it from your `.3ds` image.

## Screens

Turn the phone to change the layout.

- **Upright:** the top screen is above, the touch screen below it, and the buttons underneath.
- **Landscape:** one screen is large and the other is a small map. The `<>` button swaps them.

If rotation is locked on the phone, the app keeps the current orientation.

## Controls

| On screen | 3DS control |
| --- | --- |
| Large circle on the left | Circle Pad |
| A, B, X, Y, L, R | The buttons of the same name |
| Arrows | +Control Pad |
| STA / SEL | Start / Select |
| The game's bottom screen | Touch screen |

The on-screen controls disappear while a gamepad is connected. The [default gamepad bindings](../README.md#windows-and-linux) are the same as on a PC.

## Language

On its first start the app picks English, French, German, Italian, or Spanish from the phone's language, and English for any other. It keeps that choice afterwards.

## Speed

The game is held at 30 frames per second so that every frame stays on screen equally long. On the test phone the rate varied between about 32 and 40 without the limit, which looked uneven.

The first time a scene appears, the phone compiles its shaders. This can pause the game for up to about half a second. The results are kept, so later visits don't pause for them.

## Saves and updates

- Saves are in the app's private storage and are excluded from Android's backups.
- **Uninstalling the app or clearing its data deletes the saves.**
- `adb install -r` updates the app and keeps the saves, as long as you build the new APK on the same PC. The APK is signed with that PC's debug key (`~/.android/debug.keystore`). An APK signed with another key can't replace the installed one, so keep a copy of that file.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| "This is not a decrypted European image of the game" | Choose the `LM2-EUR.cxi` from `dist/android`, not the `.3ds` file or another region's release. |
| "The copy failed" | Free about 1 GB on the phone and try again. |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | The installed app was signed with another PC's key. Build on that PC or restore its `debug.keystore`. Uninstalling also works but deletes the saves. |
| The screen doesn't turn | Turn on automatic rotation in Android. |
| Short pauses in new scenes | These are shaders being compiled. They stop once a scene has been seen. |
| The game runs slowly | Turn off power saving, which lowers the processor's speed. |

## Reporting a problem

The app writes a log of its last run to `Android/data/local.lgm2.nativeport/files/log.txt`. Copy it before you start the game again.

```bash
"$ANDROID_HOME/platform-tools/adb" pull /sdcard/Android/data/local.lgm2.nativeport/files/log.txt
```

Open an issue with the log, the phone model, the Android version, and the mission or screen. Never attach the APK, the game image, or your saves.

## Measuring

Put `KEY=VALUE` lines in a file called `debug.env` in the same folder as the log. Delete the file when you are done.

| Setting | Effect |
| --- | --- |
| `YW2_FPS=1` | Logs the frame rate and how long frames stay on screen about every five seconds |
| `LGM2_UNCAPPED=1` | Lifts the 30 FPS limit |
| `LGM2_DATA_DIR=test` | Uses separate saves and settings in a `test` folder |
| `LGM2_ORIENTATIONS=Portrait` | Fixes the orientation. Use `LandscapeLeft LandscapeRight` for landscape. |
| `LGM2_CPU_VERTEX=1` | Runs vertex programs on the CPU |

## How it differs from the PC version

- The NDK's shaderc turns the game's vertex programs into Vulkan shaders, because DXC has no Android library. The shaders and Vulkan pipelines are kept between starts.
- The two halves of the top screen are joined on the GPU instead of being read back to the CPU.
- Packed vertex attributes are off, because they crash the Adreno 740's driver.
- The x64 vertex shader JIT is not available. Until a program's Vulkan shader is ready, the interpreter handles it.
