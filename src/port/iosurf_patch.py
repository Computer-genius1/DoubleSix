#!/usr/bin/env python3
# IOSurfaceRootUserClient sMethods output-size patch (se patch [9/10]) on iPhone 6 (n61).
# Table located on n61 by fn-pointer sequence (unique hit): base 0xfffffff006ef5df8, stride 24.
# usage: python3 iosurf_patch.py <display_in.raw> <out.raw>
import sys, struct, hashlib
BASE = 0xfffffff006ef5df8
from doublesix_port_lib import Img
T = Img("n61.raw")  # for segment layout (same on checkpoint)
buf = bytearray(open(sys.argv[1], "rb").read()); OUT = sys.argv[2]
def foff(va): return T.v2f(va)
SEL = [(0, 0x3c8), (2, 0x3c8), (4, 0x3c8), (6, 0x3c8), (7, 0x3c8), (13, 0x14)]
err = []
for sel, want in SEL:
    va = BASE + sel*24 + 20
    cur = struct.unpack_from("<I", buf, foff(va))[0]
    if cur != want: err.append(f"sel{sel} @{va:#x} = {cur:#x}, expected {want:#x}")
if err:
    print("PREFLIGHT FAILED, nothing written:", *err, sep="\n  ", file=sys.stderr); sys.exit(1)
for sel, want in SEL:
    struct.pack_into("<I", buf, foff(BASE + sel*24 + 20), 0xffffffff)
for sel, _ in SEL:
    cur = struct.unpack_from("<I", buf, foff(BASE + sel*24 + 20))[0]
    if cur != 0xffffffff: err.append(f"post sel{sel}")
if err: print("POST FAILED", err, file=sys.stderr); sys.exit(2)
open(OUT, "wb").write(bytes(buf))
print("wrote", OUT, "sha256", hashlib.sha256(bytes(buf)).hexdigest())
