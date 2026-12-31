#!/usr/bin/env python3
# Apply the COMPLETE IOHIDFamily HID patch from the auto-ported n61 delta (the 6S-proven
# patch set) onto the clean hand-port kernel, replacing the incomplete hand-made serializer.
# Only the two HID runs are applied (IOHIDFamily __TEXT_EXEC + its serializer cave); the
# working A8 display (hand display_patch) is left untouched.
#   usage: python3 skeuse_hidfull.py <clean_in.raw> <delta> <out.raw>
import sys, struct
from doublesix_port_lib import Img

HID_RUN  = 0x9a9831      # n61 file offset: IOHIDFamily __TEXT_EXEC (complete HID), 8923 bytes
CAVE_RUN = 0x1330080     # n61 file offset: serializer cave block, 5524 bytes

def parse_skr1(blob):
    assert blob[:4] == b"SKR1", "not an SKR1 delta"
    out, p = [], 4
    while p < len(blob):
        o, n = struct.unpack_from("<QI", blob, p); p += 12
        out.append((o, blob[p:p + n])); p += n
    return out

def main():
    cin, dpath, out = sys.argv[1], sys.argv[2], sys.argv[3]
    img = Img(cin)                      # for VA<->fo and disasm checks
    buf = bytearray(img.b)
    runs = {o: x for o, x in parse_skr1(open(dpath, "rb").read())}
    for want in (HID_RUN, CAVE_RUN):
        if want not in runs:
            print(f"run @ {want:#x} not in delta", file=sys.stderr); sys.exit(1)

    errors = []
    # cave run: must be free (zero) in the clean kernel so we don't clobber a hand-port cave
    cave = runs[CAVE_RUN]
    cur_cave = bytes(buf[CAVE_RUN:CAVE_RUN + len(cave)])
    nz = sum(1 for b in cur_cave if b)
    if nz:
        errors.append(f"cave region {CAVE_RUN:#x} not free in clean kernel ({nz} non-zero bytes)")
    # HID run currently holds the hand-port's partial HID (getLength/QueueSize patched); we overwrite it
    hid = runs[HID_RUN]
    print(f"HID run {HID_RUN:#x} {len(hid)}B; cave run {CAVE_RUN:#x} {len(cave)}B; cave free: {nz == 0}")
    if errors:
        for e in errors: print("  -", e, file=sys.stderr)
        sys.exit(1)

    buf[HID_RUN:HID_RUN + len(hid)] = hid
    buf[CAVE_RUN:CAVE_RUN + len(cave)] = cave

    # verify: readBytes (VA 0x64cda6c) now branches somewhere, and the branch lands inside the cave run
    def fo(va): return img.v2f(va)
    def u32f(off): return struct.unpack_from("<I", buf, off)[0]
    rb_fo = fo(0xfffffff0064cda6c)
    # scan readBytes for a b/bl into the cave run and report
    cave_vlo = img.v2f  # noop ref
    # cave run VA range
    def f2v(off):
        for nm, vm, vs, foo, fs in [(s.name if hasattr(s,'name') else None,)*5] if False else []:
            pass
        return None
    print(f"readBytes @ fo {rb_fo:#x}: first words " + " ".join(f"{u32f(rb_fo+4*i):#010x}" for i in range(6)))
    # find any branch in the 0x40 bytes of readBytes that targets within the cave run
    tgt_ok = False
    for i in range(16):
        off = rb_fo + 4*i
        w = u32f(off)
        if (w & 0x7c000000) == 0x14000000:          # b/bl
            d = w & 0x3ffffff
            if d >> 25: d -= (1 << 26)
            tva = off + d*4                          # file-offset-relative (same segment)
            if CAVE_RUN <= tva < CAVE_RUN + len(cave):
                print(f"  readBytes+{4*i:#x} branches -> cave fo {tva:#x} (inside cave run) OK")
                tgt_ok = True
    print(f"  serializer wired: {tgt_ok}")
    # cave prologue/epilogue sanity
    print(f"cave[0]={u32f(CAVE_RUN):#010x}  cave[last word before pad]... ")

    open(out, "wb").write(bytes(buf))
    changed = sum(1 for a, b in zip(img.b, buf) if a != b)
    print(f"bytes changed vs clean kernel: {changed}")
    print(f"wrote {out}")

if __name__ == "__main__":
    main()
