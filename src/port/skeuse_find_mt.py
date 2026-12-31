#!/usr/bin/env python3
# Locate the n61 AppleMultitouchSPI p31 hook sites by masked code-matching from the SE (n69).
#   usage: python3 skeuse_find_mt.py <n69.raw> <n61.raw>
import sys, struct
from doublesix_port_lib import Img

# SE (n69) p31_touch sites (from tools/patch_kernelcache_p31_touch.py)
SE_START   = 0xfffffff0065b378c   # orig 0xf9400268  ldr x8,[x19]  (before registerService(0))
SE_BOOTLD  = 0xfffffff0065b4994   # orig 0xd0ffdea4  adrp x4, 0xfffffff00618a000
SE_START_ORIG  = 0xf9400268
SE_BOOTLD_ORIG = 0xd0ffdea4

def mask(w):
    # zero the immediate of PC-relative instructions so matching is slide-invariant
    if (w & 0x1f000000) == 0x10000000:                 # ADR/ADRP
        return w & 0x9f00001f
    if (w & 0x7c000000) == 0x14000000:                 # B/BL
        return w & 0xfc000000
    if (w & 0xff000010) == 0x54000000:                 # B.cond
        return w & 0xff00001f
    if (w & 0x7e000000) == 0x34000000:                 # CBZ/CBNZ
        return w & 0xff00001f
    if (w & 0x7e000000) == 0x36000000:                 # TBZ/TBNZ
        return w & 0xfff8001f
    if (w & 0x3b000000) == 0x18000000:                 # LDR/LDRSW/PRFM literal
        return w & 0xff00001f
    return w

def win(img, va, before=12, after=12):
    fo = img.v2f(va)
    return [struct.unpack_from("<I", img.b, fo + 4*i)[0] for i in range(-before, after)]

def segs(b):
    nc = struct.unpack_from("<I", b, 16)[0]; off = 32; out = []
    for _ in range(nc):
        cmd, sz = struct.unpack_from("<II", b, off)
        if cmd == 0x19:
            vm, vs, fo, fs = struct.unpack_from("<QQQQ", b, off+24)
            nm = b[off+8:off+24].rstrip(b"\0").decode()
            if "TEXT_EXEC" in nm: out.append((nm, vm, fo, fs))
        off += sz
    return out

def find(se, n61, va, before=12, after=12):
    pat = [mask(w) for w in win(se, va, before, after)]
    hits = []
    for nm, vm, fo, fs in segs(n61.b):
        # scan 4-aligned instruction stream
        base = fo
        end = fo + fs - 4*(before+after)
        o = base
        while o < end:
            ok = True
            for i, pw in enumerate(pat):
                w = struct.unpack_from("<I", n61.b, o + 4*i)[0]
                if mask(w) != pw:
                    ok = False; break
            if ok:
                hit_fo = o + 4*before
                hit_va = vm + (hit_fo - fo)
                hits.append((hit_va, nm))
            o += 4
    return hits

def main():
    se = Img(sys.argv[1]); n61 = Img(sys.argv[2])
    # sanity: SE orig bytes
    print(f"SE start  @ {SE_START:#x} = {struct.unpack_from('<I', se.b, se.v2f(SE_START))[0]:#010x} (expect {SE_START_ORIG:#010x})")
    print(f"SE bootld @ {SE_BOOTLD:#x} = {struct.unpack_from('<I', se.b, se.v2f(SE_BOOTLD))[0]:#010x} (expect {SE_BOOTLD_ORIG:#010x})")
    for name, va, orig in (("start", SE_START, SE_START_ORIG), ("bootload", SE_BOOTLD, SE_BOOTLD_ORIG)):
        hits = find(se, n61, va)
        print(f"\n== {name}: SE {va:#x} -> n61 candidates ({len(hits)}):")
        for hva, seg in hits:
            cur = struct.unpack_from("<I", n61.b, n61.v2f(hva))[0]
            print(f"   n61 {hva:#x} [{seg}]  cur={cur:#010x}  stock={'yes' if cur==orig else 'NO ('+hex(cur)+')'}")
        if len(hits) != 1:
            # widen to disambiguate
            hits2 = find(se, n61, va, before=20, after=20)
            print(f"   (widened window -> {len(hits2)} hits: {[hex(h[0]) for h in hits2]})")

if __name__ == "__main__":
    main()
