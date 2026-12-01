#!/bin/bash
set -euo pipefail

source_dir="$(cd "$(dirname "$0")/.." && pwd)"
project_dir="$(dirname "$source_dir")"
work_dir="$project_dir/.work"
python="$project_dir/.conda/bin/python"
iconset="$work_dir/DeskToDo.iconset"
logo="$source_dir/deskcal/assets/images/logo.png"

mkdir -p "$work_dir/tmp" "$iconset"
for size in 16 32 128 256 512; do
    scale=$((size * 2))
    sips -z "$size" "$size" "$logo" --out "$iconset/icon_${size}x${size}.png" >/dev/null
    sips -z "$scale" "$scale" "$logo" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$work_dir/DeskToDo.icns"

cd "$source_dir"
TMPDIR="$work_dir/tmp" PYINSTALLER_CONFIG_DIR="$work_dir/pyinstaller-cache" \
    "$python" -m PyInstaller --noconfirm --distpath "$work_dir/dist" \
    --workpath "$work_dir/build" desktodo-macos.spec
codesign --verify --deep --strict "$work_dir/dist/DeskToDo.app"
