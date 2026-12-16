#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

export DEVELOPER_DIR="/Applications/Xcode.app/Contents/Developer"
if [[ ! -d "$DEVELOPER_DIR" ]]; then
    echo "ERROR: Missing Xcode developer directory: $DEVELOPER_DIR" >&2
    exit 1
fi

INFO_PLIST_SRC="$PKG_DIR/Resources/Info.plist"
if [[ ! -f "$INFO_PLIST_SRC" ]]; then
    echo "ERROR: Missing Info.plist template: $INFO_PLIST_SRC" >&2
    exit 1
fi

swift build -c release --arch arm64 --package-path "$PKG_DIR"
BIN_DIR="$(swift build -c release --arch arm64 --show-bin-path --package-path "$PKG_DIR")"
BIN_SRC="$BIN_DIR/MeguminDesktopPet"
if [[ ! -f "$BIN_SRC" ]]; then
    echo "ERROR: Built binary not found: $BIN_SRC" >&2
    exit 1
fi

APP_DIR="$PKG_DIR/build/MeguminDesktopPet.app"
rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources"

cp "$BIN_SRC" "$APP_DIR/Contents/MacOS/MeguminDesktopPet"
chmod +x "$APP_DIR/Contents/MacOS/MeguminDesktopPet"
cp "$INFO_PLIST_SRC" "$APP_DIR/Contents/Info.plist"

if command -v xattr >/dev/null 2>&1; then
    xattr -cr "$APP_DIR" 2>/dev/null || true
fi

IDENTITY=""
IDENTITY_SOURCE="ad-hoc"
if [[ -n "${MEGUMIN_CODESIGN_IDENTITY:-}" && "${MEGUMIN_CODESIGN_IDENTITY}" != "-" ]]; then
    IDENTITY="$MEGUMIN_CODESIGN_IDENTITY"
    IDENTITY_SOURCE="env:MEGUMIN_CODESIGN_IDENTITY"
elif command -v security >/dev/null 2>&1; then
    IDENTITY="$(security find-identity -v -p codesigning 2>/dev/null | awk -F'"' '/Apple Development/ {print $2; exit}' || true)"
    if [[ -n "$IDENTITY" ]]; then
        IDENTITY_SOURCE="keychain:Apple Development"
    else
        IDENTITY="$(security find-identity -v -p codesigning 2>/dev/null | awk -F'"' '/Megumin Local Dev/ {print $2; exit}' || true)"
        if [[ -n "$IDENTITY" ]]; then
            IDENTITY_SOURCE="keychain:Megumin Local Dev"
        fi
    fi
fi

if [[ -n "$IDENTITY" ]]; then
    codesign --force --deep --options runtime --sign "$IDENTITY" --identifier com.megumin.desktop-pet "$APP_DIR"
else
    codesign --force --deep --sign - --identifier com.megumin.desktop-pet "$APP_DIR"
fi

plutil -lint "$APP_DIR/Contents/Info.plist"
codesign --verify --deep --strict "$APP_DIR"

CDHASH="$(codesign -dv --verbose=4 "$APP_DIR" 2>&1 | awk -F= '/^CDHash=/ {print $2; exit}' || true)"
echo "BUILD_APP_CODESIGN source=$IDENTITY_SOURCE cdhash=${CDHASH:-unknown}"
if [[ "$IDENTITY_SOURCE" == "ad-hoc" ]]; then
    echo "TCC_HINT: Ad-hoc 签名重编后会变更 CDHash；若录屏权限未生效，请在「系统设置 → 隐私与安全性 → 录屏与系统录音」中将惠惠桌宠开关先关再开（或设置 MEGUMIN_CODESIGN_IDENTITY / 钥匙串 \"Megumin Local Dev\" 固定签名证书）。"
fi

echo "BUILD_APP_OK $APP_DIR"
