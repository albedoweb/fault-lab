#!/bin/bash
# Release binaries into the lab only. Checksums checked where the release publishes them.
set -eu
L=$(cd "$(dirname "$0")/.." && pwd)
dl() { mkdir -p "$L/pkg/$1"; [ -e "$L/pkg/$1/$3" ] || gh release download "$2" -R "$4" -p "$3" -D "$L/pkg/$1"; }
dl gc v1.5.3 gascity_1.5.3_darwin_arm64.tar.gz gastownhall/gascity
dl gc v1.5.3 gascity_1.5.3_checksums.txt gastownhall/gascity
dl bd v1.3.2 beads_1.3.2_darwin_arm64.tar.gz gastownhall/beads
dl bd v1.3.2 checksums.txt gastownhall/beads
dl dolt v2.6.0 dolt-darwin-arm64.tar.gz dolthub/dolt
dl tmux v3.8a tmux-3.8a-macos-arm64.tar.gz tmux/tmux-builds
dl flock v0.4.0 flock-0.4.0.tar.xz discoteq/flock || true
(cd "$L/pkg/gc" && grep darwin_arm64 gascity_1.5.3_checksums.txt | shasum -a 256 -c -)
(cd "$L/pkg/bd" && grep darwin_arm64 checksums.txt | shasum -a 256 -c -)
for n in gc bd dolt tmux; do mkdir -p "$L/pkg/$n/x"; tar -xzf "$L/pkg/$n/"*.tar.gz -C "$L/pkg/$n/x"; done
for b in gc bd dolt tmux; do f=$(find "$L/pkg/$b/x" -type f -name $b -perm -u+x | head -1); cp "$f" "$L/bin/$b"; done
(cd "$L/pkg" && shasum -a 256 */*.tar.* )
ls -la "$L/bin" "$L/pkg/flock"
