#!/usr/bin/env python3
# Put the COMPLETE 6S-proven HID patch onto the working-display hand-port kernel.
#   - apply delta run 20  = the full IOHIDFamily __TEXT_EXEC patch (getLength/QueueSize/
#                           entitlement/readBytes + logic), replacing the hand-made fragment
#   - write delta run 38's HID_SER6 serializer (236B) at its native fo 0x13303c0
# Everything stays at delta-native VAs, so no branch re-pointing. The hand display caves
# (fo <= 0x1330183) are left untouched. Changes are confined to run20 + HID_SER6 and asserted.
#   usage: python3 skeuse_hidport.py <clean_in.raw> <delta> <out.raw>
import sys, struct
from doublesix_port_lib import Img

HID_RUN  = 0x9a9831        # fo: IOHIDFamily __TEXT_EXEC (complete), 8923B
CAVE_RUN = 0x1330080       # fo: SE cave block (run 38)
SER      = 0x13303c0       # fo: HID_SER6 entry (native)
SER_END  = 0x13304ac       # fo: HID_SER6 end (236B)
RB       = 0xfffffff0064cda6c
GETLEN   = 0xfffffff0064cd830
QSIZE    = 0xfffffff0064cfb08

def parse_skr1(blob):
    assert blob[:4] == b"SKR1", "not SKR1"
    out, p = [], 4
    while p < len(blob):
        o, n = struct.unpack_from("<QI", blob, p); p += 12
        out.append((o, blob[p:p + n])); p += n
    return out

def main():
    cin, dpath, out = sys.argv[1], sys.argv[2], sys.argv[3]
    img = Img(cin)
    clean = img.b
    buf = bytearray(clean)
    runs = {o: x for o, x in parse_skr1(open(dpath, "rb").read())}
    hid, cave = runs[HID_RUN], runs[CAVE_RUN]
    u32 = lambda b, o: struct.unpack_from("<I", b, o)[0]

    # 1. serializer region must be free in the clean kernel (no display-cave collision)
    assert all(c == 0 for c in clean[SER:SER_END]), "HID_SER6 region not free in clean kernel"

    # apply
    buf[HID_RUN:HID_RUN + len(hid)] = hid

    # 2. run 20's ONLY dependency on the cave block must be readBytes -> HID_SER6
    #    (scan the applied IOHIDFamily region at instruction alignment; the run is byte-granular)
    for j in range((HID_RUN + 3) & ~3, HID_RUN + len(hid) - 3, 4):
        w = u32(buf, j)
        if (w & 0x7c000000) == 0x14000000:           # b/bl
            d = w & 0x3ffffff
            if d >> 25: d -= 1 << 26
            t = j + d * 4
            if CAVE_RUN <= t < CAVE_RUN + len(cave):
                assert SER <= t < SER_END, f"run20 branches into cave outside HID_SER6 @ fo {j:#x} -> {t:#x}"
    buf[SER:SER_END] = cave[SER - CAVE_RUN: SER_END - CAVE_RUN]

    # 3. changes confined to run20 + HID_SER6, nothing else touched
    diff = [i for i in range(len(buf)) if buf[i] != clean[i]]
    stray = [i for i in diff if not (HID_RUN <= i < HID_RUN + len(hid) or SER <= i < SER_END)]
    assert not stray, f"stray changes outside allowed regions: {stray[:8]}"
    # hand display caves explicitly intact
    assert buf[0x1330040:0x1330184] == clean[0x1330040:0x1330184], "hand display caves changed!"

    # 4. post-verify the wiring
    rb = img.v2f(RB)
    br = u32(buf, rb + 0x18)
    d = br & 0x3ffffff
    if d >> 25: d -= 1 << 26
    tgt = rb + 0x18 + d * 4
    assert (br & 0x7c000000) == 0x14000000 and tgt == SER, f"readBytes does not branch to HID_SER6 (got {tgt:#x})"
    assert u32(buf, img.v2f(GETLEN)) == 0x91008114, "getLength not patched"
    assert u32(buf, img.v2f(QSIZE)) == 0xd503201f, "QueueSize not patched"
    assert u32(buf, SER) == u32(cave, SER - CAVE_RUN), "HID_SER6 first word mismatch"

    open(out, "wb").write(bytes(buf))
    print(f"run20 {len(hid)}B @ {HID_RUN:#x}; HID_SER6 236B @ {SER:#x}")
    print(f"total bytes changed vs clean: {len(diff)}  (confined to run20 + serializer)")
    print(f"readBytes -> HID_SER6 @ {SER:#x} OK; getLength/QueueSize patched OK; display caves intact OK")
    print(f"wrote {out}")

if __name__ == "__main__":
    main()
