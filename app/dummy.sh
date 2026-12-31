#!/bin/bash
# dummy.sh: what "DoubleSix Dummy.app" runs: the real menu, questions and order of doublesix.sh with a made-up iPhone.
# Nothing is downloaded, built or sent to a device. The made-up phone remembers what was done to it until the app quits.
set -euo pipefail
cd "$(dirname "$0")"
export PATH=/usr/bin:/bin:/usr/sbin:/sbin; unset PYTHONHOME PYTHONPATH
APP=$(ps -o ppid= -p "$PPID" | tr -d ' '); P="${TMPDIR:-/tmp}/doublesix-dummy"
for d in "$P"-*; do [ ! -d "$d" ] || kill -0 "${d##*-}" 2>/dev/null || rm -rf "$d"; done   # left by an app that has quit
T="$P-$APP"; export HOME="$T" DOUBLESIX_WORK="$T/w" DOUBLESIX_BIN="$T/bin" PYTHON="$T/py"   # bin stays empty: no tool here can reach a real phone
if [ ! -d "$T" ]; then
    mkdir -p "$T/w/image" "$T/w/download" "$T/w/flash_gpt/new"; echo on > "$T/at"; echo stock > "$T/gpt"; echo 12.5.8 > "$T/ios"
    printf '#!/bin/sh\necho 100\n' > "$PYTHON"; chmod 755 "$PYTHON"
fi
if ls "$T"/w/modem_backup/*/done >/dev/null 2>&1 && [ ! -f "$T/off_once" ]; then touch "$T/off_once"; echo off > "$T/at"; fi   # once set up, it has been switched off: for trying Just Boot
[ "$(cat "$T/gpt")" != stock ] || [ "$(cat "$T/at")" != off ] || echo on > "$T/at"   # not erased: it starts its own iOS again
. ./doublesix.sh

at() { [ "$(cat "$T/at")" = "$1" ]; }
bar() { local i; for i in $(seq 0 "$4"); do printf '\r%s: %d of %d%s' "$1" $(($2 * i / $4)) "$2" "$3"; sleep .2; done; echo; }   # name, size, unit, steps
up() { local i; echo "-> $1"; for i in 10.0 35.5 60.2 85.4 100.0; do printf '\r[====      ] %5s%%' $i; sleep .2; done; echo; }
model() { echo "Dummy iPhone 6"; }
usb_serial() { if at on; then printf 'a%.0s' {1..40}; elif at ramdisk; then echo "SSHRD_Script Sep 22 2022"; else return 1; fi; }
dev_info() {   # an erased phone that restarts ends in recovery mode
    if at dfu; then printf 'ECID: 0x10\nPRODUCT: iPhone7,2\nMODEL: n61ap\nMODE: DFU\nSRTG: iBoot-1992\n'; elif at off; then printf 'ECID: 0x10\nPRODUCT: iPhone7,2\nMODE: Recovery\n'; fi
}
idev() { case "$*" in *ActivationState) echo Activated;; *UniqueChipID) echo 16;; *ProductType) echo iPhone7,2;; *ProductVersion) cat "$T/ios";; esac; }
ssh_on() { :; }   # jailbroken
room() { :; }
cmp() { :; }
mac_tools() { :; }
deps() { say "Checking tools"; sleep .5; echo "tools ok"; }
download() { deps; echo "Fetching Cydia and its packages"; sleep 2; say "Downloading Apple firmware"; bar ios6_rootfs.dmg.enc 968 " MB" 20; bar ios10_iBSS.im4p 1 " MB" 2; bar ios10_rootfs.dmg 1903 " MB" 40; mkdir -p "$DL/packages"; touch "$DL"/{ios6_rootfs.dmg.enc,ios10_rootfs.dmg,packages/all}; }
boot_files() { say "Building boot chain"; sleep 2; touch "$IMG"/{iBSS,iBEC,DeviceTree,kernelcache}.img4; echo "boot files ready"; }
build() {
    deps; say "Decrypting Apple's iOS 6 root filesystem"; bar "decrypting ios6_rootfs.dmg" 942 " MB" 15
    say "Rebuilding the iOS 6 system"; bar "copying ios6_rootfs.dmg" 1282 " MB" 15; bar "applying overlay.tar" 54716 "" 15
    say "Packing root.tar + data.tar"; bar "packing root.tar" 54716 "" 15; touch "$IMG"/{root,data}.tar; printf 'root.tar entries=1\ndata.tar entries=1\n' > "$IMG/manifest.txt"
    boot_files
}
wait_dfu() {
    at dfu || { say "Please put the iPhone in DFU mode."; ( command sleep 23; ! kill -0 $$ 2>/dev/null || echo dfu > "$T/at" ) & }   # a bit after the app's countdown is over
    until at dfu; do sleep .3; done
}
ramdisk() {
    deps; if at ramdisk && [ ! -f "$STALE" ]; then return; fi
    [ ! -f "$STALE" ] || echo "The ramdisk has to start again."
    echo off > "$T/at"; wait_dfu; say "Booting the SSH ramdisk (try 1/5)"; echo "-> exploit"; sleep 2
    local x; for x in iBSS iBEC logo ramdisk "device tree" "trust cache" kernel; do up "$x"; done; rm -f "$STALE"; echo ramdisk > "$T/at"; echo "Ramdisk ready"
}
GPT() { case $1 in state) cat "$T/gpt";; build) touch "$WORK/flash_gpt/new/"{primary,backup}.bin;; esac; }
SSH() { case "$*" in */sbin/mount) ;; */sbin/reboot) echo off > "$T/at";; *seek=1\ *) cat >/dev/null; echo clean > "$T/gpt"; rm -f "$T/nossh";; *dd\ of*|*tar*|*/bin/sh\ -s*) cat >/dev/null;; esac; }
N() { case $1 in read) bar "$3" 2338 " MB" 40 >&2;; *) die "the dummy does not do this: $1";; esac; }
MINE() { case $1 in check) printf '  %-24s saved\n' "Siri (FairPlay papers)" "Push (activation key)" "GPS (modem files)";; files) (cd "$T"; mkdir -p x/baseband_data x/IC-Info; tar -cf - x);; identity) echo id;; esac; }
boot_once() { local x; echo "-> exploit"; sleep 2; for x in iBSS iBEC "device tree" kernel; do up "$x"; done; echo on > "$T/at"; echo 6.1.4 > "$T/ios"; }
reach() { [ -f "$T/nossh" ] || return 0; echo x >> "$T/nossh"; [ "$(grep -c x "$T/nossh")" -gt 14 ]; }   # removed after the setup; "installed" again once the app has asked for it
PHONE() { case "$*" in "grep -q 127.0.0.1"*) [ ! -f "$T/nossh" ];; *libgpsbridge*) [ "$(cat "$T/ios")" = 6.1.4 ];; *"saveact; r="*) echo '<plist version="1.0"><dict/></plist>';; *" show") return 1;; *"dpkg -r"*) touch "$T/nossh";; *) cat >/dev/null;; esac; }
gps() {
    say "Setting up GPS"; bar ios12_modem.bbfw 25 " MB" 10; echo "Asking Apple to sign the modem software"; sleep 2; echo "Copying the modem software to the phone (try 1/5)"; sleep 2
    echo "GPS: set up. Turn on Settings > Privacy > Location Services; the first fix outside can take 15 minutes"
}
for c in curl git hdiutil ioreg ssh GASTER IRECOVERY fetch10; do eval "$c() { die 'the dummy does not do this: $c'; }"; done   # whatever is not made up above stops
menu; exit
