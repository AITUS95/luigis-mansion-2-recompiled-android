# Building Luigi’s Mansion 2

## Building for Linux x64

On Ubuntu 24.04, install the build dependencies. You need an x86-64 Linux system, a C++20 compiler with `std::format` support, CMake 3.24 or newer, Python 3.11 or newer, and Rust 1.85 or newer.

```bash
sudo apt install build-essential cmake ninja-build pkg-config python3-pil python3-png python3-cryptography \
  libssl-dev libx11-dev libxext-dev libxrandr-dev libxi-dev libxcursor-dev libxfixes-dev libxss-dev libxtst-dev \
  libxkbcommon-dev libwayland-dev libegl-dev libdecor-0-dev \
  libasound2-dev libpulse-dev libvulkan-dev
```

Install a recent Rust toolchain with [rustup](https://rustup.rs/) and confirm that `cargo --version` works in the same terminal.

From the source folder, build with your own decrypted European cartridge image and launch the game.

```bash
bash scripts/build_linux.sh --cartridge "/path/to/LM2-EUR.3ds"
./dist/linux-x64/LuigisMansion2
```

The script also accepts a compatible decrypted `.cxi`. For supported encrypted images, add `--key-file /path/to/slot0x2c.key`. Settings and saves are in `dist/linux-x64/userdata` unless you set `LGM2_DATA_DIR`.

Linux uses Vulkan by default. To try the software renderer for one session, run `LGM2_CPU_PICA=1 ./dist/linux-x64/LuigisMansion2`. To measure the frame rate, run `YW2_FPS=1 ./dist/linux-x64/LuigisMansion2` and read the `fps:` lines in the terminal. Each line measures new top-screen frames over about five seconds.

On other x86-64 distributions, install the equivalent development packages and compile locally against that distribution's libraries. Ubuntu's package names are used in the example above.

## Building for Android (experimental)

The Android port targets 64-bit ARM phones with Vulkan 1.1 and Android 9 or newer. You build the APK on an x86-64 Linux PC, because it contains code generated from your own cartridge. Keep that APK to yourself.

Install the Linux build dependencies above, a JDK 17 (`sudo apt install openjdk-17-jdk`), and the Android command-line tools. Then install the SDK packages.

```bash
export ANDROID_HOME="$HOME/Android/Sdk"
"$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --licenses
"$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" "platform-tools" "platforms;android-35" \
  "build-tools;35.0.0" "ndk;28.2.13676358" "cmake;3.31.6"
```

Build the APK, install it, and copy the game image to the phone.

```bash
bash scripts/build_android.sh --cartridge "/path/to/LM2-EUR.3ds"
"$ANDROID_HOME/platform-tools/adb" install -r dist/android/LuigisMansion2.apk
"$ANDROID_HOME/platform-tools/adb" push dist/android/LM2-EUR.cxi /sdcard/Download/
```

On its first start the app asks for `LM2-EUR.cxi` and copies it into its own folder. You can then delete the copy in Downloads. The on-screen controls disappear while a controller is connected. The `<>` button swaps the two screens.

Turn the phone upright to play with the top screen above, the touch screen below it, and the buttons under both. If the phone's rotation is locked, the app keeps the current orientation.

The first time a scene appears the phone compiles its shaders, which can cause short pauses. They are kept for later starts. The game runs at an even 30 frames per second.

For measurements, put `KEY=VALUE` lines in `debug.env` in the app's `files` folder. `YW2_FPS=1` writes the frame rate and how long frames stay up to the log, `LGM2_UNCAPPED=1` lifts the frame rate limit, and `LGM2_DATA_DIR=test` keeps the run away from your saves.

The log of the last run is `Android/data/local.lgm2.nativeport/files/log.txt`.

Uninstalling the app deletes its saves.

### Current limits

- Vertex programs become Vulkan shaders with the NDK's shaderc, because DXC has no Android library. `scripts/build_android.sh` builds shaderc once.
- Packed vertex attributes stay off, because they crash the Adreno 740's driver.
- The x64 vertex shader JIT is not available. Until a program's Vulkan shader is ready, the interpreter handles it.

## Building for Windows x64

You need Windows x64, Visual Studio with the **Desktop development with C++** workload, the Windows SDK, CMake and Ninja, and Python 3.11 or later on your PATH. The preparation script downloads and verifies the build dependencies in `build/upstream`, including those for the accelerated Vulkan renderer.

Use an image of your own European `CTR-P-AGGP` cartridge that matches the supported revision. Keep your cartridge image and any key file outside the repository. Open PowerShell in the project directory and replace the example paths with your own.

## Prepare the cartridge image

For an already decrypted `.3ds` image, run these commands.

```powershell
python -m pip install Pillow
.\scripts\prepare.ps1 -Cartridge "C:\Games\LM2-EUR-decrypted.3ds" -CodeOnly
```

For an encrypted image, supply your local retail slot `0x2C` KeyX as a text file containing 32 hexadecimal digits. You can also set the `LGM2_KEYX_2C` environment variable.

```powershell
python -m pip install cryptography Pillow
.\scripts\prepare.ps1 -Cartridge "C:\Games\LM2-EUR.3ds" -KeyFile "C:\Private\slot0x2c.key" -CodeOnly
```

If you already have a compatible decrypted CXI, place it at `extracted/LM2-EUR.cxi`, install Pillow, and run `.\scripts\prepare.ps1 -CodeOnly`. The preparation script reuses the local CXI when it exists. `-CodeOnly` verifies the RomFS and keeps its files in the CXI, where the game reads them directly.

## Build, test, and package

After preparing the image, run the following commands in order.

```powershell
.\scripts\prepare_font.ps1
.\scripts\build_release.ps1
.\scripts\run_tests.ps1
.\scripts\package.ps1
```

The Release configuration prints `Vulkan vertex shader compilation enabled` when it finds the full DXC SDK. Packaging places `dxcompiler.dll` next to `dist/LuigisMansion2.exe`. Launch the game from that folder to use the same renderer options as the benchmark build. Actual frame rates vary by hardware and scene.

For a Debug build, run `scripts/build_debug.ps1`, followed by `scripts/run_tests.ps1 -Configuration Debug`. The first build compiles a large amount of generated code. `LGM2_FAST_BUILD` speeds up iteration by disabling optimization for those sources.

## Game language

Close the game and open `userdata/settings.ini` in the same folder as `LuigisMansion2.exe`. For the packaged build, this is `dist/userdata/settings.ini`. Create the folder and file if needed. If you set `LGM2_DATA_DIR`, open `settings.ini` in that directory instead.

Add or replace the `language=` line with one of the following settings, then relaunch the game.

| Setting | Language |
| --- | --- |
| `language=1` | English |
| `language=2` | French (default) |
| `language=3` | German |
| `language=4` | Italian |
| `language=5` | Spanish |

## Shared font

The game requests a BCFNT system font at startup. `prepare_font.ps1` uses Pillow to generate a compatible font locally. [System Files Generator](https://github.com/B3n30/citra_system_archives)

The loader also accepts a local, unrelocated little-endian BCFNT. Name it `shared-font.bcfnt` and place it next to the executable, or set `LGM2_SHARED_FONT` to its path. To use it with the packaging script, place a copy at `extracted/shared-font.bcfnt` before running `scripts/package.ps1`.

## Runtime settings and diagnostics

Use the boot probe to run a time-limited startup test and capture a log.

```powershell
python tools/boot_probe.py --seconds 15 --log boot-probe.txt
python tools/boot_probe.py --graphics --seconds 15 --log boot-graphics.txt
```

The program looks for `LM2-EUR.cxi` next to the executable, then in `../extracted`. You can also pass an explicit path as a command-line argument. The program verifies the game code version before launching the recompiled code. It stores user data next to the executable by default. Use `LGM2_DATA_DIR` to select another directory. The boot probe isolates its files in `build/probe-userdata`.

Vulkan is the default renderer. Set `gpu_renderer=0` in `dist/userdata/settings.ini` to select software rendering with Direct3D 11 display.

The preparation script verifies and installs the pinned Xbyak headers for the x64 vertex shader compiler. Supported vertex programs use native SSE4.1 instructions. The interpreter handles other programs and CPUs. Set `LGM2_INTERPRET_VERTEX=1` for interpreter-only comparisons.

The preparation script installs the Windows x64 release of DXC 1.8.2505.1 by default. Its compiler DLL builds Vulkan vertex shaders in the background from the shader programs uploaded by the local game. Pending or unsupported programs run on the CPU. Pass `-WithGpuShaders:$false` to skip downloading DXC, or set `LGM2_CPU_VERTEX=1` to use CPU vertex processing with Vulkan at runtime. To use another SPIR-V-capable DXC installation, pass its executable path to CMake with `-DLGM2_DXC=...`. [Microsoft DXC 1.8.2505.1](https://github.com/microsoft/DirectXShaderCompiler/releases/tag/v1.8.2505.1)

Vulkan reads supported interleaved vertex buffers directly. Set `LGM2_UNPACK_VERTEX_INPUTS=1` to compare with the path that unpacks those attributes on the CPU.

## Automated builds and releases

GitHub Actions compiles and tests the native runtime for every enabled platform on each push to `main`. The CI build uses a synthetic entry table. A playable build and its cartridge-based tests run locally with your own image.

To release, raise the number in `VERSION` and push the change to `main`. After all platform jobs pass on the new commit, GitHub publishes Windows x64 and Linux x64 source build kits under the new tag. Ordinary commits leave the existing version and release unchanged.

To prepare playable release archives, run the regular local Release build on each platform. On Windows, also run `scripts/package.ps1`. Run `python tools/package_playable.py --rar "/path/to/rar"` on each system with the RAR command installed. The packager writes `Luigis-Mansion-2-Windows-x64-v<version>.rar` or `Luigis-Mansion-2-Linux-x64-v<version>.rar` under `dist/releases`. Extract each archive into a fresh folder, check its game launcher, and attach the two archives to the corresponding release.
