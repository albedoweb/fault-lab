#!/bin/bash
# usage: trials/setup_lab.sh {pc|pm|hk}   Installs the pinned releases into $TRIAL_LABS/<kind>. Downloads; runs no system.
# pc: PC_PKG_FROM=<a lab's pkg folder with the same release> copies it instead of `npm install`.
# pm: PM_DEPS=<requirements file of an earlier lab> for packages besides the wheel.
# hk: HK_INSTALLS_FROM=<a lab's hermes/home/installs> (Hermes's own Python runtime) is required.
set -e
R=$(cd "$(dirname "$0")/.." && pwd)
L=${TRIAL_LABS:?set TRIAL_LABS}
pin() { python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]][sys.argv[3]])' "$R/trials/pins.json" "$@"; }
case $1 in
  pc)
    mkdir -p "$L/pc/bin" "$L/pc/pristine"
    ln -sfn "$(command -v node)" "$L/pc/bin/node"
    if [ -n "$PC_PKG_FROM" ]; then cp -cR "$PC_PKG_FROM" "$L/pc/pkg"
    else mkdir -p "$L/pc/pkg" && (cd "$L/pc/pkg" && npm install "paperclipai@$(pin paperclip version)"); fi ;;
  pm)
    ver=$(pin puppetmaster version); P=$L/pm
    mkdir -p "$P/pkg"
    curl -sf "https://pypi.org/pypi/puppetmaster-ai/$ver/json" > "$P/pkg/pypi.json"
    url=$(python3 -I -c 'import json,sys;print([u for u in json.load(open(sys.argv[1]))["urls"] if u["filename"].endswith(".whl")][0]["url"])' "$P/pkg/pypi.json")
    whl=$P/pkg/puppetmaster_ai-$ver-py3-none-any.whl
    curl -sfL -o "$whl" "$url"
    [ "$(shasum -a 256 "$whl" | awk '{print $1}')" = "$(pin puppetmaster wheel_sha256)" ] || { echo 'wheel hash differs'; exit 1; }
    python3 -m venv "$P/venv"
    if [ -n "$PM_DEPS" ] && grep -vi '^puppetmaster' "$PM_DEPS" > "$P/pkg/others.txt"; then "$P/venv/bin/pip" install -q -r "$P/pkg/others.txt"; fi
    "$P/venv/bin/pip" install -q "$whl"
    "$P/venv/bin/pip" freeze --all ;;
  hk)
    H=$L/hk/hermes
    mkdir -p "$H/home"
    cp -cR "${HK_INSTALLS_FROM:?set HK_INSTALLS_FROM}" "$H/home/installs"
    uv venv --python 3.14 "$H/venv"
    # v1.1.1 refuses to build a wheel and asks for an editable install
    VIRTUAL_ENV="$H/venv" uv pip install -e "$L/src/hermes-agent" ;;
  *) echo "usage: $0 {pc|pm|hk}"; exit 2 ;;
esac
echo SETUP-DONE "$1"
