#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d upstream/.git ]; then
    git clone --depth 1 --branch v1.3.0 https://github.com/R-Dilipkumar/LiveSub-Offline-Translator.git upstream
fi
python3 patch_livesub.py upstream
cd upstream
chmod +x ./gradlew
./gradlew --no-daemon :app:assembleDebug
printf '\nAPK 输出: %s\n' "$(pwd)/app/build/outputs/apk/debug/app-debug.apk"