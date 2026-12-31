#!/usr/bin/env python3
"""madvfree_patch.py IN OUT (raw n61 kernel). iOS 6's free() gives unused 4K pages back with madvise(MADV_FREE). This kernel widens that to whole 16K pages, so when memory runs low
(camera, big apps) heap blocks still in use next to the freed ones turn to zeros and unrelated daemons crash. MADV_FREE_REUSABLE gives up exactly the 4K pages asked for: use it for both."""
import struct, sys
sys.dont_write_bytecode = True
from doublesix_port_lib import Img
src, dst = sys.argv[1:]; T = Img(src); k = bytearray(T.b); u = lambda va: struct.unpack_from("<I", k, T.v2f(va))[0]
FREE, TAB = 0xfffffff0073a2d90, 0xfffffff0073a2e10          # madvise(): the case for advice 5, and its switch table
assert TAB + struct.unpack("<i", struct.pack("<I", u(TAB + 5 * 4)))[0] == FREE and TAB + struct.unpack("<i", struct.pack("<I", u(TAB + 7 * 4)))[0] == FREE + 0x10, "unexpected switch table"
assert (u(FREE), u(FREE + 0x10)) == (0x321f07e3, 0x321d03e3), "unexpected code"   # mov w3, #6 (VM_BEHAVIOR_FREE); mov w3, #8 (VM_BEHAVIOR_REUSABLE)
struct.pack_into("<I", k, T.v2f(FREE), 0x321d03e3); open(dst, "wb").write(k); print("1 instruction at", hex(FREE))
