#!/usr/bin/env python3
"""iosurf_planes64_patch.py IN OUT (raw n61 kernel). iosurf_planes_patch.py gave EVERY program iOS 6's 0x28-byte plane entries; the 64-bit video helper uses iOS 10's
IOSurface and needs the original 0x1c-byte ones. The client's shared_ro address (info+8) tells which: only 64-bit programs have addresses above 4 GB."""
import struct, sys
from doublesix_port_lib import Img
HOOK, STOCK_NEXT, CAVE = 0xfffffff00668f64c, 0xfffffff00668f650, 0xfffffff006e54190
OLD = [0xF9406529, 0xF940042C, 0x9101202A, 0xF900014C, 0xA940352B, 0xA900B54B, 0x2942352B, 0x2903354B, 0xB940192B, 0xB900214B, 0xB900255F, 0x91014129, 0x9100A14A, 0x71000508, 0x54FFFEA1, 0xD65F03C0]
T = Img(sys.argv[1]); b = bytearray(T.b)
def b_(s, d): return 0x14000000 | ((d - s) >> 2 & 0x3ffffff)
NEW = [0xF940042C, 0xD360FD8D, 0xB500022D] + OLD + [0xF9406529]      # ldr x12,[x1,#8]; lsr x13,x12,#32; cbnz x13, 1f; <old cave>; 1: ldr x9,[x9,#0xc8]; b stock
NEW.append(b_(CAVE + 4 * len(NEW), STOCK_NEXT))
o = T.v2f(CAVE); n = len(NEW); assert NEW[2 + (NEW[2] >> 5 & 0x7ffff)] == 0xF9406529 and 2 + (NEW[2] >> 5 & 0x7ffff) == n - 2     # cbnz lands on "1:"
assert struct.unpack_from("<I", b, T.v2f(HOOK))[0] == b_(HOOK, CAVE) and struct.unpack_from("<I", b, T.v2f(STOCK_NEXT))[0] == 0x91006D29
assert list(struct.unpack_from(f"<{n}I", b, o)) == OLD + [0] * (n - len(OLD)), "cave is not as expected"
struct.pack_into(f"<{n}I", b, o, *NEW); open(sys.argv[2], "wb").write(b); print(f"{n} words at {CAVE:#x}")
