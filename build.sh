#!/usr/bin/env bash
# Build Meeting Alerts.app and a disk image to share with colleagues.
#
#   ./build.sh          -> dist/Meeting Alerts.app and dist/Meeting-Alerts-<version>.dmg
#
# Needs this folder's .venv (./install.sh --no-start makes it) and client_secret.json, which is
# built into the app. Because of that, share the .dmg inside the company only.
set -euo pipefail
cd "$(dirname "$0")"
say() { printf '\033[1m==> %s\033[0m\n' "$*"; }

[[ -f client_secret.json ]] || { echo "client_secret.json is missing - see docs/INSTALL.md step 3."; exit 1; }
[[ -x .venv/bin/python ]] || { echo "No .venv - run ./install.sh --no-start first."; exit 1; }
PY=.venv/bin/python

say "Installing build packages"
"$PY" -m pip install --quiet -r requirements.txt -r requirements-app.txt
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' meeting_join_alert.py)

say "Building Meeting Alerts.app $VERSION"
rm -rf build "dist/Meeting Alerts" "dist/Meeting Alerts.app"
"$PY" -m PyInstaller --noconfirm --log-level WARN --distpath dist --workpath build MeetingAlerts.spec

say "Making the disk image"
STAGE=$(mktemp -d)
cp -R "dist/Meeting Alerts.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
DMG="dist/Meeting-Alerts-$VERSION.dmg"
rm -f "$DMG"
hdiutil create -quiet -volname "Meeting Alerts" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
rm -rf "$STAGE"

say "Done: $DMG ($(du -h "$DMG" | cut -f1))"
echo "Unsigned: colleagues approve it once in System Settings → Privacy & Security → Open Anyway."
