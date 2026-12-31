#!/bin/bash
# Makes out/DoubleSix.app: the app with everything in it, for Intel and Apple silicon. Nobody has to install anything to use it.
# Also makes out/DoubleSix.dmg from it, and "out/DoubleSix Dummy.app", which only pretends (dummy.sh).
# usage: build.sh [SSHRD_Script]   the toolkit doublesix.sh fetched
# needs Xcode and python3 with pip. Downloads Python and its packages once (about 87 MB, into cache/).
set -euo pipefail
RD="$(cd "${1:-$(dirname "$0")/../bin/SSHRD_Script}" && pwd)"; cd "$(dirname "$0")"
VERSION=1.0; PBS=https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215
A=out/DoubleSix.app; R=$A/Contents/Resources; T=$R/SSHRD_Script
rm -rf out; mkdir -p cache $A/Contents/MacOS $T/Darwin $T/other $T/sshtars

# the window
for a in arm64 x86_64; do swiftc -O -target $a-apple-macos11 main.swift -o out/app-$a & done; wait
lipo -create out/app-arm64 out/app-x86_64 -o $A/Contents/MacOS/DoubleSix
mkdir out/icon.iconset; for n in 16 32 128 256 512; do sips -z $n $n icon.png --out out/icon.iconset/icon_${n}x$n.png; sips -z $((n * 2)) $((n * 2)) icon.png --out out/icon.iconset/icon_${n}x$n@2x.png; done >/dev/null; iconutil -c icns out/icon.iconset -o $R/icon.icns
plutil -convert xml1 -o $A/Contents/Info.plist - <<PLIST
{"CFBundleIdentifier": "com.doublesix.installer", "CFBundleName": "DoubleSix", "CFBundleExecutable": "DoubleSix", "CFBundlePackageType": "APPL", "CFBundleIconFile": "icon", "CFBundleShortVersionString": "$VERSION", "CFBundleVersion": "$VERSION",
 "LSMinimumSystemVersion": "11.0", "LSApplicationCategoryType": "public.app-category.utilities", "NSHighResolutionCapable": true, "NSPrincipalClass": "NSApplication", "NSHumanReadableCopyright": "GPL-2.0-or-later"}
PLIST

# DoubleSix itself
cp ../doublesix.sh ../LICENSE NOTICE.txt run.sh $R/; cp -R ../licenses $R/licenses; mkdir $R/release; cp ../release/overlay.tar $R/release/; cp -R ../files $R/files
mkdir $R/tools; cp ../tools/{build_flash_image,n61,overlay,own,skeuse_gpt,usb,vfdecrypt}.py $R/tools/; cp -R ../tools/phone $R/tools/phone
$A/Contents/MacOS/DoubleSix --check   # also: a page for every question in doublesix.sh

# the toolkit: only what its licences let us pass on. doublesix.sh fetches the rest (../files/mactools.txt) and the two files that are partly Apple's
cp $RD/{sshrd.sh,README.md,LICENSE} $T/; cp $RD/other/bootlogo.im4p $T/other/; cp $RD/sshtars/README.md $T/sshtars/
cp $RD/Darwin/gaster shims/{gtar,jq} $T/Darwin/
(cd $T && shasum -a 256 -c --quiet "$OLDPWD/tools.sha256") || { echo "a tool is not the one that was tested (tools.sha256)"; exit 1; }

# Python
python_for() {   # uname -m, its name there, checksum, pip platforms...
    local a=$1 f=cache/python-$1.tar.gz p=$R/python-$1; [ -f $f ] || { curl -L --fail -o $f.part "$PBS-$2-apple-darwin-install_only_stripped.tar.gz"; mv $f.part $f; }
    echo "$3  $f" | shasum -a 256 -c --quiet; mkdir -p $p
    tar -xf $f -C $p --strip-components 1 --exclude 'python/include' --exclude 'python/share' --exclude '*/test' --exclude '*/idlelib' --exclude '*/tkinter' --exclude '*/turtledemo' --exclude '*/ensurepip' --exclude '*/site-packages/*' \
        --exclude 'python/lib/tcl*' --exclude 'python/lib/tk*' --exclude 'python/lib/itcl*' --exclude 'python/lib/thread*' --exclude 'python/lib/libtcl*' --exclude 'python/lib/libtk*' --exclude '*_tkinter*' --exclude '*_dbm.*' --exclude '*_gdbm.*'   # the last two hold databases (Berkeley DB, GNU dbm) that nothing here uses and whose licences ask for their source
    python3 -m pip install -q --disable-pip-version-check --cache-dir cache/pip --no-deps --no-compile --only-binary=:all: --require-hashes -r requirements.txt --python-version 3.13 --implementation cp --abi cp313 --abi abi3 --abi none "${@:4}" --target $p/lib/python3.13/site-packages
}
python_for arm64 aarch64 d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8 --platform macosx_11_0_arm64 --platform macosx_10_9_universal2 & one=$!
python_for x86_64 x86_64 f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0 --platform macosx_10_13_x86_64 --platform macosx_10_9_universal2; wait $one
for a in arm64 x86_64; do $R/python-$(uname -m)/bin/python3 -I -B -m compileall -q -f -j 0 --invalidation-mode unchecked-hash $R/python-$a/lib/python3.13; done   # or Python writes them into the app later, which breaks its signature

# shortcut: signed without an Apple Developer ID, so macOS asks the user to allow it once; sign and notarize when there is one
find $R -type f \( -name '*.dylib' -o -name '*.so' \) -print0 | xargs -0 codesign -f -s - 2>/dev/null
! grep -rlF "$HOME" $A || { echo "these files name the folder of whoever built this"; exit 1; }
xattr -cr $A; codesign -f -s - $A; codesign --verify --strict $A

# the dummy: the same window and script, with dummy.sh in place of run.sh and none of the tools
B="out/DoubleSix Dummy.app"; mkdir -p "$B/Contents/MacOS" "$B/Contents/Resources/tools"
cp $A/Contents/MacOS/DoubleSix "$B/Contents/MacOS/"; cp $A/Contents/Info.plist "$B/Contents/"; cp $R/{icon.icns,doublesix.sh} "$B/Contents/Resources/"; cp -R $R/tools/phone "$B/Contents/Resources/tools/"; cp dummy.sh "$B/Contents/Resources/run.sh"
plutil -replace CFBundleName -string "DoubleSix Dummy" "$B/Contents/Info.plist"; plutil -replace CFBundleIdentifier -string com.doublesix.dummy "$B/Contents/Info.plist"
xattr -cr "$B"; codesign -f -s - "$B"; codesign --verify --strict "$B"

# what goes on the GitHub release
mkdir out/dmg; cp -R $A out/dmg/; ln -s /Applications out/dmg/Applications
hdiutil create -quiet -volname DoubleSix -srcfolder out/dmg -fs HFS+ -format ULMO out/DoubleSix.dmg; hdiutil verify -quiet out/DoubleSix.dmg
rm -rf out/dmg out/app-* out/icon.*; ls out
