#!/usr/bin/env bash
# Builds the Linux programs into $SEEK_BUILD_DIR (default ~/seek-build), which should be on a Linux
# filesystem: /mnt/c is slow and holds the Windows builds. Pass names to build only those.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
out=${SEEK_BUILD_DIR:-$HOME/seek-build}
export PATH="$HOME/.cargo/bin:$HOME/.local/blood:$PATH"
mkdir -p "$out"

for name in "${@:-all}"; do
    case $name in
        all) "$0" rust cpp blood ;;
        rust) (cd "$repo/rust" && cargo build --release --target-dir "$out/rust") ;;
        cpp)
            cmake -S "$repo/cpp" -B "$out/cpp" -G Ninja -DCMAKE_BUILD_TYPE=Release
            cmake --build "$out/cpp"
            ;;
        blood) mkdir -p "$out/blood" && (cd "$repo/blood" && blood build seek.main -o "$out/blood/seek") ;;
        *) echo "unknown implementation: $name" >&2; exit 2 ;;
    esac
done
