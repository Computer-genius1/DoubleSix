#!/bin/bash
# build.sh: makes out/com.doublesix.wififix_*.deb on a Mac with Xcode
set -euo pipefail; cd "$(dirname "$0")"; W=$PWD/work; D=$W/deb; T=$D/Library/MobileSubstrate/DynamicLibraries; rm -rf ./work ./out; mkdir -p "$W/s1" "$W/s2" "$W/t" "$T" "$D/DEBIAN" "$D/usr/bin" "$D/Library/LaunchDaemons" "$D/usr/share/doc/com.doublesix.wififix" out
# tried on this Mac first, loaded into a program that stands for wifid
M="-target x86_64-apple-macos10.13 -Wall -Werror"; xcrun clang $M -framework CoreFoundation -o "$W/t/wifid" test_tweak.c
xcrun clang $M -DNAME='"wifid"' -DMARK="\"$W/t/mark\"" -dynamiclib -framework CoreFoundation -o "$W/t/tweak.dylib" tweak.c; cp "$W/t/wifid" "$W/t/other"
"$W/t/wifid" plain; DYLD_INSERT_LIBRARIES=$W/t/tweak.dylib "$W/t/wifid"; test -s "$W/t/mark"; rm "$W/t/mark"; DYLD_INSERT_LIBRARIES=$W/t/tweak.dylib "$W/t/other" plain; test ! -e "$W/t/mark"
# for the phone: armv7, which every iPhone, iPad and iPod touch with iOS 6 runs
SDK=$(xcrun --sdk iphoneos --show-sdk-path); C=(xcrun clang -target armv7-apple-ios6.0 -isysroot "$SDK" -Wno-incompatible-sysroot -Os -fno-stack-protector -D_FORTIFY_SOURCE=0 -Wall -Werror -ffile-prefix-map="$W"=.)
"${C[@]}" -DNAME='"wifid"' -c tweak.c -o "$W/tweak.o"; "${C[@]}" -c helper.c -o "$W/helper.o"
NM="xcrun nm" python3 -I ../web/stub.py armv7 "$W/tweak.o" "$W/s1"; NM="xcrun nm" python3 -I ../web/stub.py armv7 "$W/helper.o" "$W/s2"
xcrun ld -dylib -arch armv7 -platform_version ios 6.0 6.0 -bind_at_load -install_name /Library/MobileSubstrate/DynamicLibraries/WiFiFix.dylib -o "$T/WiFiFix.dylib" "$W/tweak.o" "$W"/s1/*.tbd
xcrun ld -arch armv7 -platform_version ios 6.0 6.0 -bind_at_load -e _main -o "$D/usr/bin/wififix" "$W/helper.o" "$W"/s2/*.tbd
codesign -f -s - "$T/WiFiFix.dylib"; codesign -f -s - "$D/usr/bin/wififix"
cp filter.plist "$T/WiFiFix.plist"; cp job.plist "$D/Library/LaunchDaemons/com.doublesix.wififix.plist"; cp control postinst prerm postrm "$D/DEBIAN/"; cp ../../LICENSE "$D/usr/share/doc/com.doublesix.wififix/"
find "$D" -type d -exec chmod 755 {} +; find "$D" -type f -exec chmod 644 {} +; chmod 755 "$D"/DEBIAN/p* "$D/usr/bin/wififix" "$T/WiFiFix.dylib"
for s in postinst prerm postrm; do sh -n $s; done; plutil -lint job.plist filter.plist; if grep -rlF "$W" "$D"; then echo "names the builder's folder"; exit 1; fi
python3 -I ../web/deb.py "$D" "out/com.doublesix.wififix_$(sed -n 's/^Version: //p' control)_iphoneos-arm.deb"
