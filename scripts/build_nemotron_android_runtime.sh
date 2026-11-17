#!/usr/bin/env bash
set -euo pipefail

dest=$(realpath -m "$1")
ndk="$ANDROID_HOME/ndk/28.2.13676358"
sherpa_sha=da171455cc21e88980fd8a3d6c7d2de3d0eb46df
runtime_version=1.28.2
work="$RUNNER_TEMP/tralive-nemotron-native"
mkdir -p "$work/sherpa" "$work/ort"
cd "$work"
curl -fLsS --retry 4 --max-time 210 \
    "https://codeload.github.com/JulianPscheid/sherpa-onnx/tar.gz/$sherpa_sha" -o sherpa.tar.gz
tar xzf sherpa.tar.gz -C sherpa --strip-components=1
curl -fLsS --retry 4 --max-time 240 \
    "https://github.com/csukuangfj/onnxruntime-libs/releases/download/v$runtime_version/onnxruntime-android-$runtime_version.zip" -o ort.zip
unzip -q ort.zip -d ort
headers=$(find "$work/ort" -name onnxruntime_cxx_api.h -print -quit)
test -n "$headers"
export SHERPA_ONNXRUNTIME_INCLUDE_DIR=${headers%/*}
for abi in arm64-v8a x86_64; do
    runtime=$(find "$work/ort" -path "*/$abi/libonnxruntime.so" -print -quit)
    test -n "$runtime"
    export SHERPA_ONNXRUNTIME_LIB_DIR=${runtime%/*}
    build="$work/build-$abi"
    cmake -S sherpa -B "$build" -G Ninja \
        -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
        -DANDROID_ABI="$abi" -DANDROID_PLATFORM=android-29 -DANDROID_STL=c++_static \
        -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON \
        -DSHERPA_ONNX_ENABLE_JNI=ON -DSHERPA_ONNX_ENABLE_C_API=OFF \
        -DSHERPA_ONNX_ENABLE_PYTHON=OFF -DSHERPA_ONNX_ENABLE_TESTS=OFF \
        -DSHERPA_ONNX_ENABLE_CHECK=OFF -DSHERPA_ONNX_ENABLE_PORTAUDIO=OFF \
        -DSHERPA_ONNX_ENABLE_TTS=OFF -DSHERPA_ONNX_ENABLE_WEBSOCKET=OFF \
        -DSHERPA_ONNX_ENABLE_SPEAKER_DIARIZATION=OFF -DSHERPA_ONNX_ENABLE_BINARY=OFF \
        -DSHERPA_ONNX_LINK_LIBSTDCPP_STATICALLY=OFF
    cmake --build "$build" --target sherpa-onnx-jni --parallel 2
    jni=$(find "$build" -name libsherpa-onnx-jni.so -print -quit)
    test -n "$jni"
    module=sherpa/android/SherpaOnnxAar/sherpa_onnx/src/main/jniLibs
    install -Dm644 "$jni" "$module/$abi/libsherpa-onnx-jni.so"
    install -Dm644 "$runtime" "$module/$abi/libonnxruntime.so"
    "$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip" --strip-unneeded "$module/$abi/libsherpa-onnx-jni.so"
done

sdk="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
if ! test -d "$ANDROID_HOME/platforms/android-34"; then
    "$sdk" --install platforms\;android-34
fi
cd sherpa/android/SherpaOnnxAar
# GitHub's tarball may represent shared Kotlin source as symlinks. Gradle
# follows files in this module and the matching source checkout is present.
chmod +x gradlew
./gradlew --no-daemon :sherpa_onnx:assembleRelease
install -Dm644 sherpa_onnx/build/outputs/aar/sherpa_onnx-release.aar "$dest"
