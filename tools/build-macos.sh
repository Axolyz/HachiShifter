#!/usr/bin/env bash
set -euo pipefail

source_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
build_dir=${1:-"$source_dir/build-macos"}
if (( $# > 0 )); then shift; fi

if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
    printf '%s\n' 'Use an Apple Silicon Mac with a native arm64 shell.' >&2
    exit 1
fi

export CMAKE_BUILD_PARALLEL_LEVEL=${CMAKE_BUILD_PARALLEL_LEVEL:-2}
# JUCE builds its helper in a nested CMake invocation. Give both the same SDK.
if [[ -z ${SDKROOT:-} ]]; then
    clt_sdk="$(xcode-select -p)/SDKs/MacOSX.sdk"
    if [[ -d $clt_sdk ]]; then
        SDKROOT=$(cd "$clt_sdk" && pwd -P)
    else
        SDKROOT=$(xcrun --sdk macosx --show-sdk-path)
    fi
fi
export SDKROOT
if [[ -n ${HACHI_FETCH_DIRECTORY:-} ]]; then
    set -- "-DFETCHCONTENT_BASE_DIR=$HACHI_FETCH_DIRECTORY" "$@"
fi
source_commit=$(git -C "$source_dir" rev-parse HEAD)
upstream_commit=$(git -C "$source_dir" merge-base HEAD upstream/dev 2>/dev/null || true)
source_dirty=false
if [[ -n $(git -C "$source_dir" status --porcelain) ]]; then source_dirty=true; fi
build_source="$build_dir/hachi-build-source.txt"
rm -f -- "$build_source"

cmake -S "$source_dir" -B "$build_dir" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0 \
    "-DCMAKE_OSX_SYSROOT=$SDKROOT" \
    "-DCMAKE_C_COMPILER=$(xcrun --find clang)" \
    "-DCMAKE_CXX_COMPILER=$(xcrun --find clang++)" \
    -DHACHI_ENABLE_ONNX_ANALYSIS=ON \
    -DHACHI_DISPLAY_VERSION=macOS-dev \
    "$@"
cmake --build "$build_dir" --target HachiShifterNext
printf '%s\n' "$source_commit" "$upstream_commit" "$source_dirty" > "$build_source"
