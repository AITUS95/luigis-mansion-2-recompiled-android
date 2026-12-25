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
