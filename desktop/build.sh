#!/bin/sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip
"$work/venv/bin/python" -m pip install --quiet --disable-pip-version-check pyinstaller dmgbuild "$root[pdf,tls]"
cd "$work"
"$work/venv/bin/pyinstaller" --noconfirm --onedir --name studyhall --collect-data studyhall --collect-submodules studyhall \
  --distpath "$work/dist" --workpath "$work/build" --specpath "$work/build" "$root/packaging/launcher.py"
rm -rf "$here/sidecar/studyhall"
mkdir -p "$here/sidecar"
ditto "$work/dist/studyhall" "$here/sidecar/studyhall"
cp "$root/LICENSE" "$here/sidecar/studyhall/LICENSE"
PATH="$HOME/.cargo/bin:$PATH" "$work/venv/bin/python" "$root/packaging/notices.py" --out "$here/sidecar/studyhall/THIRD-PARTY-NOTICES.txt" \
  --extra pdf --extra tls --cargo "$here/src-tauri/Cargo.toml"
cd "$here"
npm install --silent --no-audit --no-fund
dmg=0
prev=""
for a in "$@"; do
  shift
  if [ "$prev" = "--bundles" ]; then
    case ",$a," in *,dmg,*) dmg=1 ;; esac
    a=$(printf '%s' "$a" | tr ',' '\n' | { grep -v '^dmg$' || true; } | paste -sd, -)
    if [ "$dmg" = 1 ]; then
      case ",$a," in *,app,*) ;; *) a="${a:+$a,}app" ;; esac
    fi
  fi
  set -- "$@" "$a"
  prev=$a
done
PATH="$HOME/.cargo/bin:$PATH" npx tauri build "$@"
if [ "$dmg" = 1 ]; then
  bundle="$here/src-tauri/target/release/bundle"
  version=$("$work/venv/bin/python" -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$here/src-tauri/tauri.conf.json")
  rm -rf "$bundle/dmg"
  mkdir -p "$bundle/dmg"
  "$work/venv/bin/dmgbuild" -s "$here/dmg/settings.py" -D app="$bundle/macos/Studyhall.app" -D icon="$here/src-tauri/icons/icon.icns" \
    -D background="$here/dmg/background.tiff" Studyhall "$bundle/dmg/Studyhall_${version}_$(uname -m).dmg"
fi
