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

# Deleting the old executable while it is mapped makes tccd fail to resolve
# proc_pidpath_audittoken, even if both releases have the same certificate.
require_stopped_pet() {
    local status=0
    /usr/bin/pgrep -x MeguminDesktopPet >/dev/null || status=$?
    case "$status" in
        1) return 0 ;;
        0) echo '惠惠桌宠仍在运行。请先从桌宠菜单正常退出，再安装更新。当前应用未被替换。' >&2 ;;
        *) echo '无法检查桌宠运行状态，已取消安装。' >&2 ;;
    esac
    exit 1
}
require_stopped_pet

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

# An ad-hoc discovery result means "no trusted identity found", never permission
# to ship an ad-hoc update. A local leaf needs no system-wide trust exception.
BUNDLE_ID=com.megumin.desktop-pet
DEST="$PKG_DIR/build/MeguminDesktopPet.app"
SIGNING_DIR="$HOME/Library/Application Support/$BUNDLE_ID"
PIN="$SIGNING_DIR/signing.sha1"
die() { echo "ERROR: $*" >&2; exit 1; }

if [[ -e "$PIN" ]]; then
    pinned="$(cat "$PIN")"
    [[ "$pinned" =~ ^[A-F0-9]{40}$ ]] || die "Invalid signing pin in $PIN"
    if [[ "$IDENTITY_SOURCE" != env:* ]]; then
        IDENTITY="$pinned"
        IDENTITY_SOURCE="pinned"
    fi
elif [[ -z "$IDENTITY" ]]; then
    IDENTITY="$(security find-identity -p codesigning | awk -F'"' '
        $2 == "Megumin Local Dev" {split($1,fields," "); print fields[2]}')"
    [[ "$IDENTITY" != *$'\n'* ]] || die "Multiple local identities. Set MEGUMIN_CODESIGN_IDENTITY to the intended certificate fingerprint."
    IDENTITY_SOURCE="keychain:Megumin Local Dev"
fi
if [[ -z "$IDENTITY" || "$IDENTITY" == "-" ]]; then
    echo 'TCC_HINT: Install a stable signing identity first. For this Mac run scripts/setup_local_signing.sh once.' >&2
    die "Refusing to replace the desktop pet with an ad-hoc build."
fi

mkdir -p "$PKG_DIR/build"
stage="$(mktemp -d "$PKG_DIR/build/.pet-stage.XXXXXXXX")"
APP_DIR="$stage/MeguminDesktopPet.app"
cleanup() {
    # Only the private staging path is disposable. Never delete the live app.
    rm -rf "$APP_DIR"
    rm -f "$stage"/leaf-* "$stage"/previous.zip
    rmdir "$stage" 2>/dev/null || true
}
trap cleanup EXIT

swift build -c release --arch arm64 --package-path "$PKG_DIR"
BIN_DIR="$(swift build -c release --arch arm64 --show-bin-path --package-path "$PKG_DIR")"
BIN_SRC="$BIN_DIR/MeguminDesktopPet"
if [[ ! -f "$BIN_SRC" ]]; then
    echo "ERROR: Built binary not found: $BIN_SRC" >&2
    exit 1
fi

mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources"

cp "$BIN_SRC" "$APP_DIR/Contents/MacOS/MeguminDesktopPet"
chmod +x "$APP_DIR/Contents/MacOS/MeguminDesktopPet"
cp "$INFO_PLIST_SRC" "$APP_DIR/Contents/Info.plist"

plutil -lint "$APP_DIR/Contents/Info.plist"
[[ "$(plutil -extract CFBundleIdentifier raw "$APP_DIR/Contents/Info.plist")" == "$BUNDLE_ID" ]] || die 'Bundle ID changed'
codesign --force --options runtime --timestamp=none --sign "$IDENTITY" --identifier "$BUNDLE_ID" "$APP_DIR"
codesign --verify --deep --strict "$APP_DIR"
codesign -d --extract-certificates="$stage/leaf-" "$APP_DIR"
leaf="$(shasum -a 1 "$stage/leaf-0" | awk '{ print toupper($1) }')"
[[ "$leaf" =~ ^[A-F0-9]{40}$ ]] || die "No signing certificate"
if [[ -n "${pinned:-}" && "$pinned" != "$leaf" ]]; then
    die "The signing certificate changed. The installed app was not replaced."
fi
requirement() {
    codesign -d -r- "$1" 2>&1 | sed -nE 's/^#? ?designated => //p'
}
dr="$(requirement "$APP_DIR")"
[[ -n "$dr" && "$dr" != *cdhash* && ( "$dr" == *certificate* || "$dr" == *anchor* ) ]] || die "Unstable designated requirement: $dr"
CDHASH="$(codesign -dv --verbose=4 "$APP_DIR" 2>&1 | awk -F= '/^CDHash=/ {print $2; exit}' || true)"
echo "BUILD_APP_CODESIGN source=$IDENTITY_SOURCE cdhash=${CDHASH:-unknown}"
echo "BUILD_APP_REQUIREMENT $dr"

require_stopped_pet
if [[ -e "$DEST" ]]; then
    previous="$(requirement "$DEST")"
    if [[ "$previous" == cdhash* && -z "${pinned:-}" ]]; then
        echo "TCC_HINT: Migrating the former ad-hoc app. macOS may require one new consent."
    else
        [[ -n "$previous" && "$previous" == "$dr" ]] || die "Installed signing identity differs. Keeping existing app."
        codesign --verify --strict -R="$previous" "$APP_DIR"
    fi
    ditto -c -k --keepParent "$DEST" "$stage/previous.zip"
    mv -f "$stage/previous.zip" "$PKG_DIR/build/previous.zip"
fi
mkdir -p "$SIGNING_DIR"
if [[ ! -e "$PIN" ]]; then
    (umask 077; set -C; printf '%s\n' "$leaf" > "$PIN")
fi
if [[ -e "$DEST" ]]; then
    # Both paths live on the same volume. Keep the previous bundle intact until
    # build, signing, verification, identity comparison and backup all succeed.
    swift -e 'import Darwin
        // Recheck after Swift compilation, right before the atomic swap.
        import Foundation
        let processes = Process()
        processes.executableURL = URL(fileURLWithPath: "/usr/bin/pgrep")
        processes.arguments = ["-x", "MeguminDesktopPet"]
        processes.standardOutput = FileHandle.nullDevice
        try processes.run()
        processes.waitUntilExit()
        guard processes.terminationStatus == 1 else {
            fputs("Desktop pet active or process check failed. Update cancelled.\n", stderr)
            exit(1)
        }
        if renamex_np(CommandLine.arguments[1], CommandLine.arguments[2], UInt32(RENAME_SWAP)) != 0 {
            perror("replace pet app"); exit(1)
        }' "$APP_DIR" "$DEST"
else
    mv "$APP_DIR" "$DEST"
fi
echo "BUILD_APP_OK $DEST"
