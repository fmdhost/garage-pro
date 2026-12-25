#!/bin/bash
# Finish the CANDIDATE native-window macOS build: Developer ID sign (hardened runtime) + dmg + notarize + staple.
# Run on George's Mac AFTER unlocking the login keychain, which holds the Developer ID key and the notary profile:
#     security unlock-keychain ~/Library/Keychains/login.keychain-db      (prompts for the login password)
# This produces a RELEASE-GRADE candidate dmg. It does NOT touch the GitHub release or the public SHA256SUMS.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
OUT="build_out/candidate"
APP="$OUT/dist/SaveGarage.app"
DMG="$OUT/dist/SaveGarage-1.68.1-macos-candidate.dmg"
IDENT="Developer ID Application: George Taylor (JAWY4BN6BL)"
ENT="$ROOT/scripts/macos_candidate.entitlements"

echo "== Developer ID sign (hardened runtime, timestamp, deep, entitlements) =="
codesign --force --deep --options runtime --timestamp --entitlements "$ENT" --sign "$IDENT" "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
echo "== build dmg =="
rm -f "$DMG"
STAGE="$OUT/dist/dmgstage_final"; rm -rf "$STAGE"; mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"; ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "Save Garage" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
rm -rf "$STAGE"
echo "== sign dmg =="
codesign --force --timestamp --sign "$IDENT" "$DMG"
echo "== notarize (keychain profile SaveGarage) =="
xcrun notarytool submit "$DMG" --keychain-profile SaveGarage --wait
echo "== staple + validate =="
xcrun stapler staple "$DMG"
xcrun stapler validate "$DMG"
spctl -a -t open --context context:primary-signature -v "$DMG" || true
shasum -a 256 "$DMG"
ls -la "$DMG"
