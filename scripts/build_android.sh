#!/usr/bin/env bash
# Builds the ARM64 APK on an x86-64 Linux PC. Takes the same options as build_linux.sh.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -z "${ANDROID_HOME:-}" ]]; then
    echo "Set ANDROID_HOME to your Android SDK folder. See BUILD.md." >&2
    exit 1
fi

options=()
if [[ "${1:-}" == --ci ]]; then
    options+=(-PruntimeOnly)
    python3 "$root/tools/prepare_linux.py" --dependencies-only
else
    python3 "$root/tools/prepare_linux.py" "$@"
fi

# The app turns the game's vertex programs into Vulkan shaders with the NDK's shaderc.
ndk="$ANDROID_HOME/ndk/28.2.13676358"
shaderc="$root/build/upstream/shaderc-android"
if [[ ! -f "$shaderc/libshaderc.a" ]]; then
    mkdir -p "$shaderc"
    "$ndk/ndk-build" -j"$(nproc)" NDK_PROJECT_PATH="$shaderc" NDK_OUT="$shaderc/obj" NDK_LIBS_OUT="$shaderc/libs" \
        APP_BUILD_SCRIPT="$ndk/sources/third_party/shaderc/Android.mk" APP_STL=c++_static APP_ABI=arm64-v8a \
        APP_PLATFORM=android-28 libshaderc_combined
    cp "$shaderc/obj/local/arm64-v8a/libshaderc_combined.a" "$shaderc/libshaderc.a"
fi

# SDL's Android template ships the Gradle wrapper.
wrapper="$root/build/upstream/SDL3-3.4.0-linux/android-project/gradlew"
chmod +x "$wrapper"
"$wrapper" -p "$root/android" --no-daemon "${options[@]}" assembleRelease

mkdir -p "$root/dist/android"
cp "$root/android/app/build/outputs/apk/release/app-release.apk" "$root/dist/android/LuigisMansion2.apk"
if [[ ${#options[@]} -eq 0 ]]; then
    cp "$root/extracted/LM2-EUR.cxi" "$root/dist/android/"
fi
printf 'Built %s/dist/android/LuigisMansion2.apk\n' "$root"
