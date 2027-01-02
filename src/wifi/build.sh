#!/bin/bash
# build.sh: makes out/com.doublesix.wififix_*.deb on a Mac with Xcode
set -euo pipefail; cd "$(dirname "$0")"; W=$PWD/work; D=$W/deb; T=$D/Library/MobileSubstrate/DynamicLibraries; rm -rf ./work ./out; mkdir -p "$W/t" "$T" "$D/DEBIAN" "$D/usr/bin" "$D/Library/LaunchDaemons" "$D/usr/share/doc/com.doublesix.wififix" out
# tried on this Mac first, loaded into a program that stands for wifid
M="-target x86_64-apple-macos10.13 -Wall -Werror"; xcrun clang $M -framework CoreFoundation -o "$W/t/wifid" test_tweak.c
xcrun clang $M -DNAME='"wifid"' -DMARK="\"$W/t/mark\"" -dynamiclib -framework CoreFoundation -o "$W/t/tweak.dylib" tweak.c; cp "$W/t/wifid" "$W/t/other"
"$W/t/wifid" plain; DYLD_INSERT_LIBRARIES=$W/t/tweak.dylib "$W/t/wifid"; test -s "$W/t/mark"; rm "$W/t/mark"; DYLD_INSERT_LIBRARIES=$W/t/tweak.dylib "$W/t/other" plain; test ! -e "$W/t/mark"
# for the phone: armv7 for every 32-bit device with iOS 6 or 7, arm64 for the 64-bit ones, which came with iOS 7
SDK=$(xcrun --sdk iphoneos --show-sdk-path)
for t in "armv7 6.0" "arm64 7.0"; do
    set -- $t; O=$W/$1; mkdir -p "$O/s1" "$O/s2"; C=(xcrun clang -target "$1-apple-ios$2" -isysroot "$SDK" -Wno-incompatible-sysroot -Os -fno-stack-protector -D_FORTIFY_SOURCE=0 -Wall -Werror -ffile-prefix-map="$W"=.)
    "${C[@]}" -DNAME='"wifid"' -c tweak.c -o "$O/tweak.o"; "${C[@]}" -c helper.c -o "$O/helper.o"
    NM="xcrun nm" python3 -I ../web/stub.py "$1" "$O/tweak.o" "$O/s1"; NM="xcrun nm" python3 -I ../web/stub.py "$1" "$O/helper.o" "$O/s2"
    xcrun ld -dylib -arch "$1" -platform_version ios "$2" "$2" -bind_at_load -install_name /Library/MobileSubstrate/DynamicLibraries/WiFiFix.dylib -o "$O/WiFiFix.dylib" "$O/tweak.o" "$O"/s1/*.tbd
    xcrun ld -arch "$1" -platform_version ios "$2" "$2" -bind_at_load -e _main -o "$O/wififix" "$O/helper.o" "$O"/s2/*.tbd; done
xcrun lipo -create "$W/armv7/WiFiFix.dylib" "$W/arm64/WiFiFix.dylib" -output "$T/WiFiFix.dylib"; xcrun lipo -create "$W/armv7/wififix" "$W/arm64/wififix" -output "$D/usr/bin/wififix"
codesign -f -s - "$T/WiFiFix.dylib"; codesign -f -s - "$D/usr/bin/wififix"
cp filter.plist "$T/WiFiFix.plist"; cp job.plist "$D/Library/LaunchDaemons/com.doublesix.wififix.plist"; cp control postinst prerm postrm "$D/DEBIAN/"; cp ../../LICENSE "$D/usr/share/doc/com.doublesix.wififix/"
find "$D" -type d -exec chmod 755 {} +; find "$D" -type f -exec chmod 644 {} +; chmod 755 "$D"/DEBIAN/p* "$D/usr/bin/wififix" "$T/WiFiFix.dylib"
for s in postinst prerm postrm; do sh -n $s; done; plutil -lint job.plist filter.plist; if grep -rlF "$W" "$D"; then echo "names the builder's folder"; exit 1; fi
python3 -I ../web/deb.py "$D" "out/com.doublesix.wififix_$(sed -n 's/^Version: //p' control)_iphoneos-arm.deb"
