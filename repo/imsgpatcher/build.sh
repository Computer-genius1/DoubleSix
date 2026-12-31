#!/bin/bash
# Tests patch.sh on a made-up file, then builds ../debs/co.calvink19.imsgpatcher_*.deb. Needs dpkg (brew install dpkg). Then run ../../tweak/repo.py.
set -euo pipefail
cd "$(dirname "$0")"; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
printf '<dict>\n\t<key>mms</key>\n\t<true/>\n\t<key>sms</key>\n\t<true/>\n\t<key>telephony</key>\n\t<true/>\n</dict>\n' > "$W/on"; awk '/>sms</ {print; getline; sub("true", "false")} {print}' "$W/on" > "$W/off"
sed "s,^F=[^ ]*,F=$W/f," patch.sh > "$W/patch"
run() { : > "$W/ask"; CYDIA="9 1" bash "$W/patch" "$@" 9> "$W/ask"; }
is() { cmp "$W/f" "$W/$1"; [ "$(cat "$W/ask")" = "$2" ] || { echo "asked Cydia for: $(cat "$W/ask")"; exit 1; }; }
cp "$W/on" "$W/f"; run configure; is off finish:restart; run configure 1.0; is off ""; run upgrade 1.1; is off ""; run remove; is on finish:restart; run remove; is on ""
echo '<dict/>' > "$W/f"; cp "$W/f" "$W/none"; ! run configure > /dev/null; is none ""; run remove > /dev/null; is none ""; [ ! -e "$W/f.new" ]
mkdir -p "$W/d/DEBIAN"; cp control "$W/d/DEBIAN/"; for s in postinst prerm; do cp patch.sh "$W/d/DEBIAN/$s"; done
chmod 755 "$W/d" "$W/d/DEBIAN" "$W/d/DEBIAN/"p*; chmod 644 "$W/d/DEBIAN/control"
dpkg-deb -Zgzip --root-owner-group -b "$W/d" "../debs/co.calvink19.imsgpatcher_$(sed -n 's/^Version: //p' control)_iphoneos-arm.deb"
