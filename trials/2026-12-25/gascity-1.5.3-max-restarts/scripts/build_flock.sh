#!/bin/bash
# flock(1) for macOS, built into the lab from the discoteq/flock release source.
set -eu
L=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$L/pkg/flock/x"
tar -xJf "$L/pkg/flock/flock-0.4.0.tar.xz" -C "$L/pkg/flock/x"
S="$L/pkg/flock/x/flock-0.4.0"
if [ ! -f "$S/config.h" ]; then (cd "$S" && ./configure -q --prefix="$L/pkg/flock/x/prefix"); fi
make -s -C "$S"
cp "$S/flock" "$L/bin/flock"
"$L/bin/flock" --version
