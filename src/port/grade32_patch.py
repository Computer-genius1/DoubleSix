#!/usr/bin/env python3
"""grade32_patch.py IN OUT (raw n61 kernel). A file with both a 32-bit and a 64-bit version (AppSync Unified's installer, newer tweaks and apps) must start as
32-bit: the 64-bit one needs iOS 7+ libraries. grade_binary rates arm64 8/9 and armv6..armv7s 4..6; now arm64 gets 1, so it only wins when it is alone."""
import sys, struct
sys.dont_write_bytecode = True
from doublesix_port_lib import Img
T = Img(sys.argv[1]); b = bytearray(T.b)
for va, old, new in ((0xfffffff00743c558, 0x531d7108, 0xd503201f),        # lsl w8, w8, #3 -> nop     (CPU_SUBTYPE_ARM64_ALL: 8 -> 1)
                     (0xfffffff00743c560, 0x52800129, 0x52800029)):       # mov w9, #9 -> mov w9, #1  (CPU_SUBTYPE_ARM64_V8)
    assert T.u32(va) == old, (hex(va), hex(T.u32(va))); b[T.v2f(va):T.v2f(va) + 4] = struct.pack("<I", new)
assert len(b) == len(T.b); open(sys.argv[2], "wb").write(b); print("2 words changed")
