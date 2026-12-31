#!/usr/bin/env python3
"""fourk_nx_patch.py <in.raw> <out.raw>: A8 only. The page holding a file's code-signature limit is marked CS_VALIDATE_NX. On a 4K-page kernel
fourk_pager_data_request copies that mark to the 4K page it returns; the 16K map entry it belongs to also covers __TEXT, so it is executable and the
fault fails (SIGBUS in dyld on small plug-ins, tweaks, mstreamd, atc). The A9 path (16K kernel pages) never sets the mark; take it here too."""
import struct, sys
FO, OLD, NEW = 0x181F0C, 0x52000148, 0x320003E8   # 0xfffffff007185f0c: eor w8, w10, #1 -> mov w8, #1
d = bytearray(open(sys.argv[1], "rb").read())
assert d[FO - 0x2C:FO - 0x28] == bytes.fromhex("1f310071") and struct.unpack_from("<I", d, FO)[0] == OLD, "not the n61 14D27 kernel, or already patched"
struct.pack_into("<I", d, FO, NEW); open(sys.argv[2], "wb").write(d); print("patched 1 word")
