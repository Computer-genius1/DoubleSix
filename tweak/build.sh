#!/bin/bash
# Builds out/com.doublesix.appsize_*.deb (the Cydia tweak) and out/libgmalloc.dylib (app loader). skeuse/ holds unchanged files from Skeuse by KiwiOnGit (GPL-2.0-or-later);
# what DoubleSix changes in them is done below.
set -euo pipefail
cd "$(dirname "$0")"; T="$PWD/skeuse"; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT; rm -rf out; mkdir out
CC="xcrun clang -target armv7s-apple-ios6.0 -O1 -marm -fno-stack-protector -fno-builtin -D_FORTIFY_SOURCE=0 -Wall -Wno-incompatible-sysroot"
LD="xcrun ld -arch armv7s -dylib -platform_version ios 6.0 6.0 -no_warn_inits -not_for_dyld_shared_cache -undefined dynamic_lookup"
DL=Library/MobileSubstrate/DynamicLibraries; mkdir -p "$W/d/DEBIAN" "$W/d/$DL"
# the 6S's modules, unchanged except sbfix (see sb_only.c)
python3 -I - "$T/skeuse_sbfix.c" "$W/skeuse_sbfix.c" <<'PY'
import sys
s = open(sys.argv[1]).read()
for a, b in (('"_MKBGetDeviceLockState"', '"_skeuse_unused"'), ("    hook_passcode_objc();\n}\n\n#if SKEUSE_SIGNIN_TRACE", "}\n\n#if SKEUSE_SIGNIN_TRACE")):
    assert s.count(a) == 1, (a, s.count(a)); s = s.replace(a, b)
open(sys.argv[2], "w").write(s)
PY
# the MapsX tweak repairs the same Maps code: leave Maps to it when it is installed
python3 -I - "$T/skeuse_maps.c" "$W/skeuse_maps.c" <<'PY'
import sys
s = open(sys.argv[1]).read(); a = '    if (skeuse_enh_disabled("maps", OFF_PATH)) return;\n'
assert s.count(a) == 1; s = s.replace(a, a + '    extern int access(const char *, int); if (!access("/Library/MobileSubstrate/DynamicLibraries/MapsX.dylib", 0)) return;\n')
open(sys.argv[2], "w").write(s)
PY
$CC -fblocks -Dgetprogname=doublesix_sb_only -c "$W/skeuse_sbfix.c" -o "$W/sbfix.o"
for f in DoubleSix.c googlemaps.c keyboard.c panorama.c savefield.c sizes.m layout.m sb_only.c "$W/skeuse_maps.c" "$T"/skeuse_{enhancements,eagl_queue,music}.c; do o=${f##*/}; $CC -fblocks -c "$f" -o "$W/${o%.*}.o"; done
$LD -install_name /$DL/DoubleSix.dylib -o "$W/d/$DL/DoubleSix.dylib" "$W"/*.o "$T"/compat_tbd/{CoreFoundation,libSystem}.tbd
$LD -install_name /usr/lib/skeuse_geod.dylib -o out/skeuse_geod.dylib "$W"/skeuse_{maps,enhancements}.o "$T"/compat_tbd/{CoreFoundation,libSystem}.tbd; codesign -f -s - out/skeuse_geod.dylib
codesign -f -s - "$W/d/$DL/DoubleSix.dylib"
printf '{ Filter = { Bundles = ( "com.apple.UIKit" ); }; }\n' > "$W/d/$DL/DoubleSix.plist"
B="$W/d/Library/PreferenceBundles/DoubleSix.bundle"; L="$W/d/Library/PreferenceLoader/Preferences"; mkdir -p "$B" "$L"          # the Settings page
$CC -c settings.m -o "$W/settings.obj"; xcrun ld -arch armv7s -bundle -platform_version ios 6.0 6.0 -undefined dynamic_lookup -o "$B/DoubleSix" "$W/settings.obj" "$T"/compat_tbd/{CoreFoundation,libSystem}.tbd; codesign -f -s - "$B/DoubleSix"
plutil -convert binary1 -o "$B/Info.plist" settings-Info.plist; plutil -convert binary1 -o "$L/DoubleSix.plist" settings-entry.plist
for i in 1 2 3; do [ ! -f size-$i.png ] || sips -Z 384 size-$i.png --out "$B/size-$i.png" >/dev/null; done      # screenshots for Size descriptions
mkdir -p "$W/d/etc/apt/sources.list.d"; cp doublesix.list "$W/d/etc/apt/sources.list.d/"                                  # our repo in Cydia, for updates (repo.py)
cp control "$W/d/DEBIAN/"; chmod -R u=rwX,go=rX "$W/d"; chmod 755 "$B/DoubleSix" "$W/d/$DL/DoubleSix.dylib"
dpkg-deb -Zgzip --root-owner-group -b "$W/d" "out/com.doublesix.appsize_$(sed -n 's/^Version: //p' control)_iphoneos-arm.deb"
printf -- '--- !tapi-tbd\ntbd-version: 4\ntargets: [ armv7s-ios ]\ninstall-name: /usr/lib/skeuse_tweaks.dylib\ncurrent-version: 0\ncompatibility-version: 0\n...\n' > "$W/tw.tbd"
$CC -c apploader.c -o "$W/l.o"; $LD -install_name /usr/lib/libgmalloc.dylib -o out/libgmalloc.dylib "$W/l.o" "$T/compat_tbd/CoreFoundation.tbd" -weak_library "$W/tw.tbd" "$T/compat_tbd/libSystem.tbd"
# mtpower: backboardd switches the touch chip off and on with the screen; without it touch is often dead after a wake. Here because only libraries inserted into backboardd can do it
$CC -c appport.c -o "$W/p.o"; $CC -c "$T/skeuse_mtpower.c" -o "$W/mt.o"
$LD -install_name /usr/lib/doublesix_appport.dylib -o out/doublesix_appport.dylib "$W/p.o" "$W/mt.o" "$T"/compat_tbd/{CoreFoundation,IOKit,libSystem}.tbd
codesign -f -s - out/libgmalloc.dylib out/doublesix_appport.dylib
