#!/bin/bash
# Builds our own programs in ../release/overlay.tar that are not built by ../tweak/build.sh, into out/, and says which are exactly the shipped ones.
# skeuse/ holds unchanged files from Skeuse by KiwiOnGit (GPL-2.0-or-later); the patch_*.py files hold what DoubleSix changes in them.
# usage: build.sh [ffmpeg-4.4.4]   The folder is only for the H.264 player: https://ffmpeg.org/releases/ffmpeg-4.4.4.tar.xz (LGPL-2.1-or-later)
#        sha256 e80b380d595c809060f66f96a5d849511ef4a76a26b76eacf5778b94c3570309
set -euo pipefail
FF="${1:+$(cd "$1" && pwd)}"; cd "$(dirname "$0")"; T=skeuse; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT; rm -rf out; mkdir out
SDK="$(xcrun --sdk iphoneos --show-sdk-path)"; SYS=$T/compat_tbd/libSystem.tbd
cc6(){ xcrun clang -target armv7s-apple-ios6.0 -marm -fno-stack-protector -Wno-incompatible-sysroot "$@"; }
cc64(){ xcrun clang -target arm64-apple-ios10.0 -fno-stack-protector -Wall -Wno-incompatible-sysroot "$@"; }
ld6(){ xcrun ld -arch armv7s -platform_version ios 6.0 6.0 "$@"; }
lib6(){ ld6 -dylib -install_name "/usr/lib/$1" -o "out/$1" "${@:2}"; }
F="-fno-builtin -D_FORTIFY_SOURCE=0"; D="-not_for_dyld_shared_cache -undefined dynamic_lookup"
# tbd ARCH LIBRARY SYMBOL...: a library stub, so that nothing of Apple's is needed
tbd(){ local a=$1 l=$2 s; shift 2; s=$(printf '%s, ' "$@"); printf -- '--- !tapi-tbd\ntbd-version: 4\ntargets: [ %s-ios ]\ninstall-name: %s\nexports:\n  - targets: [ %s-ios ]\n    symbols: [ %s ]\n...\n' "$a" "$l" "$a" "${s%, }"; }
undef(){ nm -u "$1" | tr -d ' ' | sort -u; }
IOKIT=/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit; CF=/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation
# link64 NAME OBJECT TBD...: iOS 10's dyld is /usr/lib/dyld64 on this phone
link64(){
  xcrun ld -arch arm64 -platform_version ios 10.0 10.0 -bind_at_load -e _main -o "out/$1" "${@:2}"
  python3 -I - "out/$1" <<'PY'
import struct, sys
p = sys.argv[1]; b = bytearray(open(p, "rb").read()); o = 32; n = 0
for _ in range(struct.unpack_from("<I", b, 16)[0]):
    c, z = struct.unpack_from("<II", b, o)
    if c == 0xe:
        q = o + struct.unpack_from("<I", b, o + 8)[0]; assert b[q:q + 14] == b"/usr/lib/dyld\0"; b[q:o + z] = b"/usr/lib/dyld64\0".ljust(o + z - q, b"\0"); n += 1
    o += z
assert n == 1; open(p, "wb").write(b)
PY
}

# Bluetooth: low energy, and Skeuse's AirPods fix
cc6 -O1 -c ble.c -o "$W/ble.o"; lib6 doublesix_ble.dylib $D "$W/ble.o" $SYS
cc6 -O1 -c $T/skeuse_btfix.c -o "$W/bt.o"; lib6 libSkeuSEBTFix.dylib -compatibility_version 1.0 -current_version 1.0 "$W/bt.o" $T/compat_tbd/*.tbd
# GPS
cc6 -O1 $F -Wall -isysroot "$SDK" -c gpsbridge.c -o "$W/gps.o"; u=$(undef "$W/gps.o"); mkdir "$W/gps"
part(){ local s; s=$(grep -E "$3" <<<"$u" || :); [ -z "$s" ] || tbd armv7s "$2" $s > "$W/gps/$1.tbd"; }
part io $IOKIT '^_IO'; part cf $CF '^_(k?CF|_*CF)'; part usb /usr/lib/libUSBControlDynamic.dylib '^_(_ZN15USBQMI|Telephony)'; part std /usr/lib/libstdc++.6.dylib '^__ZNSs'; part objc /usr/lib/libobjc.A.dylib '^_(objc_|class_|sel_)'; part ct /System/Library/Frameworks/CoreTelephony.framework/CoreTelephony '^__CT'
tbd armv7s /usr/lib/libSystem.B.dylib $(grep -vE '^_(IO|k?CF|_*CF|_CT|_ZN15USBQMI|_ZNSs|Telephony|objc_|class_|sel_)' <<<"$u" || :) dyld_stub_binder > "$W/gps/sys.tbd"
lib6 libgpsbridge.dylib -bind_at_load -not_for_dyld_shared_cache "$W/gps.o" "$W"/gps/*.tbd
# screen buffers: kept across a respring by fbhold
cc6 -O1 $F -c doublesix_fbhold.c -o "$W/h.o"; ld6 -e _main -undefined dynamic_lookup -o out/doublesix_fbhold "$W/h.o" $SYS
cc6 -O1 $F -DQUIET -c skeuse_vsynctruth_n61.c -o "$W/v.o"; lib6 skeuse_vsyncfill.dylib -no_warn_inits $D "$W/v.o" $SYS
# graphics. skeuse_gl_rowbytes.c holds addresses of the 6S's GLEngin1: the iPhone 6's is the same build, its code 0x81000 and its data 0x80000 further
mkdir "$W/gl"; cp $T/skeuse_{compat,mtlc_client,ca_flush,iosurface_align,prof,swaptrace}.c rootapp.c "$W/gl/"; python3 -I patch_compat.py "$W/gl/skeuse_compat.c"
python3 -I - $T/skeuse_gl_rowbytes.c "$W/gl/skeuse_gl_rowbytes.c" <<'PY'
import re, sys
s = open(sys.argv[1]).read(); s = re.sub(r"0x2cf[0-9a-f]{5}(?=u?\b)", lambda m: hex(int(m[0], 16) + 0x81000), s)
open(sys.argv[2], "w").write(re.sub(r"0x2d02c[0-9a-f]{3}(?=u?\b)", lambda m: hex(int(m[0], 16) + 0x80000), s))
PY
for f in "$W"/gl/*.c; do cc6 -O1 -fblocks -c "$f" -o "${f%.c}.o"; done
lib6 libSkeuSECompat.dylib -no_warn_inits -compatibility_version 1.0 -current_version 1.0 "$W"/gl/*.o $T/compat_tbd/*.tbd
cc64 -O1 -fblocks -c $T/skeuse_mtlcd.c -o "$W/m.o"; link64 skeuse_mtlcd "$W/m.o" $T/tbd64/*.tbd
# motion chip
cc64 -O1 -c oscar.c -o "$W/osc.o"; mkdir "$W/osc"
tbd arm64 $IOKIT _IONotificationPortCreate _IONotificationPortGetRunLoopSource _IOServiceMatching _IOServiceAddMatchingNotification _IOIteratorNext _IOObjectRelease _IOServiceOpen _IOServiceClose _IOConnectCallStructMethod > "$W/osc/io.tbd"
tbd arm64 $CF _CFRunLoopGetCurrent _CFRunLoopAddSource _CFRunLoopRun _kCFRunLoopDefaultMode > "$W/osc/cf.tbd"
tbd arm64 /usr/lib/libSystem.B.dylib ___stderrp _fprintf _fputc _fstat _fwrite _mach_task_self_ _mmap _open _pthread_create _pthread_detach _sleep _time dyld_stub_binder > "$W/osc/sys.tbd"
link64 doublesix_oscar "$W/osc.o" "$W"/osc/*.tbd
# Wi-Fi firmware loader
cc6 -O1 $F -c $T/skeuse_wifiloader.c -o "$W/wl.o"; ld6 -bind_at_load -e _main -o out/skeuse_wifiloader "$W/wl.o" $T/tbd/*.tbd
# tweak loader
python3 -I patch_tweaks.py $T/skeuse_tweaks.c "$W/skeuse_tweaks.c"; cc6 -O1 $F -c "$W/skeuse_tweaks.c" -o "$W/a.o"; cc6 -O1 $F -c tweaks_stub.c -o "$W/b.o"
lib6 skeuse_tweaks.dylib -no_warn_inits $D "$W/a.o" "$W/b.o" $SYS
nm out/skeuse_tweaks.dylib | grep -qE '000[048c]000 S _skeuse_tramp_pool' || { echo "the trampoline pool must start on a 16K page"; exit 1; }
# crash guards and logs: SpringBoard (cfgdbg, sbstack), powerd (pdfix)
cc6 -O2 -D_FORTIFY_SOURCE=0 -fvisibility=hidden -c skeuse_sbstack_n61.c -o "$W/s.o"; lib6 skeuse_sbstack.dylib -no_warn_inits "$W/s.o" $SYS
xcrun clang -target armv7s-apple-ios6.0 -isysroot "$SDK" -Os -fno-stack-protector -c skeuse_pdfix.c -o "$W/p.o"; lib6 skeuse_pdfix.dylib -no_warn_inits $D "$W/p.o" $SYS
cc6 -c skeuse_cfgdbg.c -o "$W/c.o"; lib6 skeuse_cfgdbg.dylib $D "$W/c.o" $SYS
python3 -I - out/skeuse_cfgdbg.dylib $(nm out/skeuse_cfgdbg.dylib | awk '$3=="_my_exit"||$3=="_my__exit"{print $1}') <<'PY'
import struct, sys     # exit() and _exit() called themselves forever: leave with the system call itself (mov r12, #1; svc 0x80)
b = bytearray(open(sys.argv[1], "rb").read()); assert len(sys.argv) == 4
for a in sys.argv[2:]:
    a = int(a, 16); assert struct.unpack_from("<2I", b, a) == (0xe92d4080, 0xe1a0700d); struct.pack_into("<2I", b, a, 0xe3a0c001, 0xef000080)
open(sys.argv[1], "wb").write(b)
PY
# camera, video recording
python3 -I patch_camera.py $T/h6isp_mediacapture.c "$W/h6isp.c" n61_sensors.h; cc6 -O2 -D_FORTIFY_SOURCE=0 -c "$W/h6isp.c" -o "$W/cam.o"
ld6 -dylib -install_name /System/Library/MediaCapture/H6ISP.mediacapture -exported_symbol _H6ISPCaptureDeviceCreate -o out/H6ISP.mediacapture "$W/cam.o" $T/tbd/libSystem.tbd
cp $T/gpu_games_camera_vtd_ipc.h "$W/"; python3 -I patch_video.py $T "$W"
cc6 -O2 -D_FORTIFY_SOURCE=0 -c "$W/enc.c" -o "$W/enc.o"; tbd armv7s /usr/lib/libSystem.B.dylib $(undef "$W/enc.o") dyld_stub_binder > "$W/enc.tbd"
ld6 -dylib -install_name /System/Library/VideoEncoders/H264H2.videoencoder -exported_symbol _H264H2EncoderRegister -o out/H264H2.videoencoder "$W/enc.o" "$W/enc.tbd"
cc64 -O2 -D_FORTIFY_SOURCE=0 -c "$W/vtd.c" -o "$W/vtd.o"; tbd arm64 /usr/lib/libSystem.B.dylib $(undef "$W/vtd.o") dyld_stub_binder > "$W/vtd.tbd"; link64 skeuse_vtd "$W/vtd.o" "$W/vtd.tbd"
# H.264 player
if [ -n "$FF" ]; then
  TBD="$PWD/$T/compat_tbd/libSystem_h264.tbd"; CC="xcrun clang -target armv7s-apple-ios6.0 -marm -fno-stack-protector -D_FORTIFY_SOURCE=0 -Wno-incompatible-sysroot"
  [ -f "$FF/libavcodec/libavcodec.a" ] || (cd "$FF"
    ./configure --enable-cross-compile --arch=arm --cpu=cortex-a9 --target-os=darwin --cc="$CC" --as="$CC" --enable-neon --enable-asm --disable-everything --disable-autodetect \
      --disable-programs --disable-doc --disable-avdevice --disable-avformat --disable-swscale --disable-swresample --disable-avfilter --disable-network --enable-pthreads --disable-debug \
      --enable-small --enable-decoder=h264 --enable-parser=h264 --enable-static --disable-shared --enable-pic --extra-cflags="-O2 -fPIC" --extra-ldflags="-nostdlib -Wl,-platform_version,ios,6.0,6.0 -Wl,-e,_main $TBD"
    for n in ATANF ATAN2F CBRT CBRTF COSF ERF EXP2 EXP2F EXPF HYPOT LDEXPF LLRINT LLRINTF LOG2 LOG2F LRINT LRINTF POWF RINT ROUND ROUNDF SINF TRUNC TRUNCF; do sed -i '' "s/#define HAVE_$n 0/#define HAVE_$n 1/" config.h; done
    grep -q "#define HAVE_NEON 1" config.h; make -j4 libavcodec/libavcodec.a libavutil/libavutil.a)
  $CC -O2 -I"$FF" -c $T/h264sw_videodecoder.c -o "$W/h264sw_dec.o"
  ld6 -dylib -install_name /System/Library/VideoDecoders/H264H2.videodecoder -exported_symbol _H264H2Register -dead_strip -o out/H264H2.videodecoder "$W/h264sw_dec.o" "$FF/libavcodec/libavcodec.a" "$FF/libavutil/libavutil.a" "$TBD"
fi

for f in out/*; do case $f in *wifiloader) codesign -f -s - --entitlements $T/skeuse_wifiloader.ent.plist $f;; *) codesign -f -s - $f;; esac; done
python3 -I - ../release/overlay.tar <<'PY'
import hashlib, json, os, sys, tarfile
with tarfile.open(sys.argv[1]) as t: want = {e["p"].split("/")[-1]: e["h"] for e in json.load(t.extractfile("manifest.json"))["entries"] if "h" in e and e.get("how") != "same"}
# skeuse_cfgdbg and skeuse_pdfix were built from another folder: their code is the same, their build ID is not
for n in sorted(os.listdir("out")): print("same as shipped " if hashlib.sha1(open("out/" + n, "rb").read()).hexdigest() == want[n] else "DIFFERENT       ", n)
PY
