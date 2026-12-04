#!/bin/sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip
"$work/venv/bin/python" -m pip install --quiet --disable-pip-version-check pyinstaller "$root[pdf]"
cd "$work"
"$work/venv/bin/pyinstaller" --noconfirm --onedir --name studyhall --collect-data studyhall --collect-submodules studyhall \
  --distpath "$work/dist" --workpath "$work/build" --specpath "$work/build" "$root/packaging/launcher.py"
rm -rf "$here/sidecar/studyhall"
mkdir -p "$here/sidecar"
ditto "$work/dist/studyhall" "$here/sidecar/studyhall"
cd "$here"
npm install --silent --no-audit --no-fund
PATH="$HOME/.cargo/bin:$PATH" npx tauri build "$@"
