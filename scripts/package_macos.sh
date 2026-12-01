#!/bin/bash
set -euo pipefail

source_dir="$(cd "$(dirname "$0")/.." && pwd)"
project_dir="$(dirname "$source_dir")"
work_dir="$project_dir/.work"

bash "$source_dir/scripts/build_macos.sh"
app="$work_dir/dist/DeskToDo.app"
version="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$app/Contents/Info.plist")"

mkdir -p "$project_dir/releases"
stage="$(mktemp -d "$work_dir/dmg.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT

mkdir "$stage/payload"
ditto "$app" "$stage/payload/DeskToDo.app"
ln -s /Applications "$stage/payload/Applications"

name="DeskToDo-$version-macOS-arm64.dmg"
hdiutil create -srcfolder "$stage/payload" -volname "DeskToDo $version" \
    -fs HFS+ -format UDZO "$stage/$name"
hdiutil verify "$stage/$name"
mv -f "$stage/$name" "$project_dir/releases/$name"
cd "$project_dir/releases"
shasum -a 256 "$name" > "$name.sha256"
printf '%s\n' "$PWD/$name"
