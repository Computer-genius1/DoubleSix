#!/usr/bin/env python3
"""port_camera.py N69_STOCK IN OUT: the 6S's p28 iosurf_accel + p29 kernel patches for n61 (14D27): iOS 6 image-scaler requests
(IOSurfaceAccelerator selectors 0, 1, 4), which the camera preview and photos use. Both kernels have the same driver, moved by a constant.
Runs the 6S patchers on the stock 6S kernel and copies the words they changed; every site is checked against its stock word first."""
import sys, os, struct
sys.dont_write_bytecode = True
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here + "/..", here + "/../../Skeuse/tools"]
import patch_kernelcache_p28 as p, patch_kernelcache_p29 as p29
from doublesix_port_lib import Img, Mapper, dis1
n69, inp, out = sys.argv[1:]
DRV = (0xfffffff0064e5000, 0xfffffff0064e7000); CAVE = (0xfffffff006e53a00, 0xfffffff006e53b60); SHIFT = 0x1700; SM = 0xfffffff006e90c98
class K(p.K):      # stock input: other drivers' patches expect p25-p27 first and are not wanted here
    def patch(s, va, old, new, label):
        try: super().patch(va, old, new, label)
        except RuntimeError:
            if DRV[0] <= va < DRV[1] or SM <= va < SM + 0x180: raise
k = K(open(n69, "rb").read()); p.apply_p28(k, set(), {"iosurf_accel"}); p29.apply_p29(k)
A, T = Img(n69), Img(inp); M = Mapper(A, T); buf = bytearray(T.b); hooks = []; caves = 0
def mv(va):
    if CAVE[0] <= va < CAVE[1]: return va + SHIFT
    assert DRV[0] <= va < DRV[1], f"branch out of the driver: {va:#x}"
    return M.map_va(va)
def move(va, w):
    if w & 0x7c000000 == 0x14000000:   # b/bl
        d = w & 0x3ffffff; d -= (d >> 25) << 26; dst = va + d * 4
        return w & 0xfc000000 | (mv(dst) - mv(va)) // 4 & 0x3ffffff
    assert w & 0x1f000000 != 0x10000000, hex(va)   # adr/adrp
    return w
def put(t, old, w):
    cur = struct.unpack_from("<I", buf, T.v2f(t))[0]
    if cur == w: return
    assert cur == old, f"{t:#x}: {cur:08x}, expected {old:08x}"
    struct.pack_into("<I", buf, T.v2f(t), w)
for lo, hi in DRV, CAVE:
    for va in range(lo, hi, 4):
        old, new = A.u32(va), k.u32(va)
        if old == new: continue
        t = mv(va); put(t, old, move(va, new))
        if lo == CAVE[0]: caves += 1; continue
        f, g = A.v2f(va) // 4, T.v2f(t) // 4; same = int((A.m[f - 10:f + 31] == T.m[g - 10:g + 31]).sum())
        assert same == 41, (hex(va), same); hooks.append(t); print(f"{t:x}  {dis1(old)}  ->  {move(va, new):08x}")
# the selector table: find it by its first two functions, then relax the two size checks
i = T.b.find(struct.pack("<Q", M.map_va(p29.USER_TRANSFER_STUB))) - 8; assert i > 0 and i % 8 == 0
for n, old in (0, 0xffffffff), (1, 0xc8), (4, 0x20):
    q = struct.unpack_from("<6Q", T.b, i + n * 0x30); r = struct.unpack_from("<6Q", A.b, A.v2f(SM) + n * 0x30)
    assert q[1] == M.map_va(r[1]) and q[2:] == r[2:] and q[4] == old, (n, q); put(T.f2v(i + n * 0x30 + 0x20), old, 0xffffffff)
assert len(hooks) == 3 and 60 < caves < 88, (len(hooks), caves)
open(out, "wb").write(buf); print(f"3 hooks, {caves} cave words, table at {T.f2v(i):#x}")
