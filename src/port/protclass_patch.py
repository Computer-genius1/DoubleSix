#!/usr/bin/env python3
"""protclass_patch.py IN OUT (raw n61 kernel). iOS 6 always has file protection; here /private/var is mounted without it, and setting a file's protection class fails with ENOTSUP.
SQLite then refuses to open every database that asks for protection, so apps with a protected Core Data store crash at launch (Nike+ Running). On such a volume, accept the class and do
nothing. Files were never encrypted here, so this loses no protection."""
import struct, sys
sys.dont_write_bytecode = True
from doublesix_port_lib import Img
src, dst = sys.argv[1:]; T = Img(src); k = bytearray(T.b); o = T.v2f(0xfffffff006dbd53c)            # cp_vnode_setclass
assert struct.unpack_from("<3I", k, o) == (0x37380160, 0x528005b7, 0x1400007c), "unexpected code"   # tbnz w0, #7, protected; mov w23, #ENOTSUP; b return
struct.pack_into("<I", k, o + 4, 0x52800017); open(dst, "wb").write(k); print("1 instruction at 0xfffffff006dbd540")
