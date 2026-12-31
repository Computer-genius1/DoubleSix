#!/usr/bin/env python3
"""port_wifi.py N69_STOCK IN OUT: the 6S's p28 Wi-Fi, 32-bit AES and keychain key-wrap kernel patches for n61 (all 14D27).
Runs the 6S patcher on the stock 6S kernel, then copies the words it changed in the two drivers and their caves. The drivers are the same
build in both kernels, moved by a constant; every hook site is checked against its stock word before anything is written."""
import sys, os, struct
sys.dont_write_bytecode = True
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here + "/..", here + "/../../Skeuse/tools"]
import patch_kernelcache_p28 as p
from doublesix_port_lib import Img, Mapper, dis1
n69, inp, out = sys.argv[1:]
DRV = [(0xfffffff0067d0000, 0xfffffff006820000), (0xfffffff00672c000, 0xfffffff006731000)]   # IO80211Family, IOAESAccelerator
CAVE = (0xfffffff006e52e00, 0xfffffff006e53190); SHIFT = 0x1700
indrv = lambda va: any(a <= va < e for a, e in DRV)
class K(p.K):      # stock input: other drivers' patches expect p25-p27 first and are not wanted here
    def patch(s, va, old, new, label):
        try: super().patch(va, old, new, label)
        except RuntimeError:
            if indrv(va): raise
k = K(open(n69, "rb").read()); p.apply_p28(k, set(), {"aes_0x835"}); p.apply_wlan32(k)
A, T = Img(n69), Img(inp); M = Mapper(A, T); buf = bytearray(T.b); hooks = []; caves = 0
def mv(va):
    if CAVE[0] <= va < CAVE[1]: return va + SHIFT
    assert indrv(va), f"branch out of the drivers: {va:#x}"
    return M.map_va(va)
def move(va, w):   # only B may cross between driver and cave
    if w & 0x7c000000 == 0x14000000:
        d = w & 0x3ffffff; d -= (d >> 25) << 26
        return w & 0xfc000000 | (mv(va + d * 4) - mv(va)) // 4 & 0x3ffffff
    assert w & 0x1f000000 != 0x10000000, hex(va)   # adr/adrp
    return w
def put(t, old, w):
    cur = struct.unpack_from("<I", buf, T.v2f(t))[0]
    if cur == w: return
    assert cur == old, f"{t:#x}: {cur:08x}, expected {old:08x}"
    struct.pack_into("<I", buf, T.v2f(t), w)
for lo, hi in DRV + [CAVE]:
    for va in range(lo, hi, 4):
        old, new = A.u32(va), k.u32(va)
        if old == new: continue
        t = mv(va); put(t, old, move(va, new))
        if lo == CAVE[0]: caves += 1
        else:   # neighbourhood must agree, pc-relative and page-offset fields masked
            f, g = A.v2f(va) // 4, T.v2f(t) // 4; same = int((A.m[f - 30:f + 31] == T.m[g - 30:g + 31]).sum())
            assert same >= 59, (hex(va), same); hooks.append(t); print(f"{t:x}  {dis1(old)}  ->  {move(va, new):08x}  ({same}/61)")
assert len(hooks) == 19 and caves > 180, (len(hooks), caves)
# AppleKeyStore KeyWrap/KeyUnwrap (sel 10/11), in front of the n61 p27 shim: w23 selector, x20 arguments, w21 result.
# shortcut: fixed byte flip, not encryption, like the 6S (saved passwords are readable from the disk); upgrade with a working SEP.
HOOK, SHIM, DONE, WRAP = 0xfffffff006a2cff0, 0xfffffff007508a50, 0xfffffff006a2d12c, 0xfffffff006e548a0
code = """
    cmp  w23, #10
    b.eq do_wrap
    cmp  w23, #11
    b.eq do_unwrap
    .inst SHIM
do_wrap:
    ldr  w8, [x20, #0x38]
    ldr  x9, [x20, #0x30]
    ldr  w10, [x20, #0x60]
    ldr  x11, [x20, #0x58]
    cbz  x9, bad
    cbz  x11, bad
    add  w12, w8, #8
    cmp  w10, w12
    b.lo bad
    movz x14, #0x6b53
    movk x14, #0x7565, lsl #16
    movk x14, #0x5257, lsl #32
    movk x14, #0x5041, lsl #48
    str  x14, [x11, x8]
    b    copy
do_unwrap:
    ldr  w8, [x20, #0x38]
    ldr  x9, [x20, #0x30]
    ldr  w10, [x20, #0x60]
    ldr  x11, [x20, #0x58]
    cbz  x9, bad
    cbz  x11, bad
    subs w12, w8, #8
    b.lo bad
    cmp  w10, w12
    b.lo bad
    mov  w8, w12
copy:
    mov  w13, #0
1:
    cmp  w13, w8
    b.hs 2f
    ldrb w14, [x9, x13]
    mvn  w14, w14
    strb w14, [x11, x13]
    add  w13, w13, #1
    b    1b
2:
    str  w12, [x20, #0x60]
    mov  w21, #0
    .inst DONE
bad:
    mov  w21, #0x2c2
    movk w21, #0xe000, lsl #16
    .inst DONE
"""
words = p.asm(WRAP, code.replace("1:\n", "1:\n"), {"SHIM": lambda pc: p.b(pc, SHIM), "DONE": lambda pc: p.b(pc, DONE)})
for i, w in enumerate(words): put(WRAP + 4 * i, 0, w)
put(HOOK, p.b(HOOK, SHIM), p.b(HOOK, WRAP))
open(out, "wb").write(buf); print(len(hooks), "hooks,", caves, "cave words, key wrap", len(words), "words at", hex(WRAP))
