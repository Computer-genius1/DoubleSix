#!/usr/bin/env python3
"""iosurf_contig_v3.py IN OUT, on a kernel with iosurf_contig_patch v2. The display needs physically contiguous buffers, but v2 made every
IOSurface contiguous, also the 12 MB camera pictures and the ISP firmware's working memory. Now: contiguous up to screen size; bigger ones, and
small ones when no contiguous memory is left, get Apple's original pageable allocation (options 0x23, task 0)."""
import sys, struct, subprocess, tempfile
sys.dont_write_bytecode = True
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from doublesix_port_lib import Img
SITE, ALLOC, CAVE = 0xfffffff00668cba4, 0xfffffff006696a24, 0xfffffff006e55280
T = Img(sys.argv[1]); b = bytearray(T.b); bl = lambda va, to: 0x94000000 | (to - va) // 4 & 0x3ffffff
def asm(text):
    with tempfile.TemporaryDirectory() as w:
        open(w + "/a.s", "w").write(text); subprocess.run(["xcrun", "clang", "-target", "arm64-apple-ios10.0", "-c", w + "/a.s", "-o", w + "/a.o"], check=True)
        t = subprocess.run(["otool", "-t", "-X", w + "/a.o"], check=True, capture_output=True, text=True).stdout.split("\n")
        return b"".join(struct.pack("<I", int(x, 16)) for l in t for x in l.split()[1:])
assert T.u32(SITE) == bl(SITE, ALLOC), "not a contig-v2 kernel"
assert T.u32(SITE - 4) == 0xf85f0100 and T.u32(SITE - 0x60) == 0x11024eaa, "contig-v2 words"
code = asm(f"""
    stp x29, x30, [sp, #-0x30]!
    mov x29, sp
    stp x1, x2, [sp, #0x10]
    str x3, [sp, #0x20]
    movz w9, #0x42, lsl #16      ;  750x1334x4 = 4.0 MB, rounded up
    cmp x2, x9
    b.hi 1f
    .long {bl(CAVE + 0x1c, ALLOC):#x}
    cbnz x0, 2f
1:
    ldp x1, x2, [sp, #0x10]
    ldr x3, [sp, #0x20]
    mov w9, #0xb0                ;  0x93 -> 0x23
    eor w1, w1, w9
    mov x0, #0
    .long {bl(CAVE + 0x38, ALLOC):#x}
2:
    ldp x29, x30, [sp], #0x30
    ret
""")
f = T.v2f(CAVE); assert not any(b[f - 0x20:f + len(code) + 0x20]), "cave in use"
b[f:f + len(code)] = code; f = T.v2f(SITE); b[f:f + 4] = struct.pack("<I", bl(SITE, CAVE))
# camera driver log flags default to 7 (firmware messages, commands, memory requests) instead of 0: diagnosis only, take out once the camera works
for va, old, new in (0xfffffff006a05a74, 0x34000120, 0x528000e8), (0xfffffff006a05a78, 0xb94033e8, 0xd503201f):
    assert T.u32(va) == old, hex(va); b[T.v2f(va):T.v2f(va) + 4] = struct.pack("<I", new)
for i in Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN).disasm(code, CAVE): print(f"{i.address:x} {i.mnemonic} {i.op_str}")
d = [i for i in range(0, len(b), 4) if b[i:i + 4] != T.b[i:i + 4]]; assert len(b) == len(T.b) and len(d) == len(code) // 4 + 3, len(d)
open(sys.argv[2], "wb").write(b); print(len(d), "words changed")
