#!/usr/bin/env python3
"""patch_kernel_gpu.py IN OUT: the 6S's `arm64ul` and `fence` kernel patches for n61 (14D27), see Skeuse/tools/patch_kernelcache_{arm64ul,fence}.py.
arm64ul: 64-bit iOS 10 programs (the shader compiler) run next to iOS 6. SECURITY: also turns AMFI library validation off, as on the 6S.
fence: a GPU write waiting on a display fence that never completes gives up after 2 ms instead of 1 s, without logging."""
import os, sys
sys.dont_write_bytecode = True
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here + "/../../Skeuse/tools")
from patch_kernelcache_p28 import K, b
from patch_kernelcache_arm64ul import adrp_add
HOOK, CAVE, STR = 0xfffffff0070d7c1c, 0xfffffff007508b00, 0xfffffff00702d1c1
k = K(open(sys.argv[1], "rb").read())
words = [0xf9456ee9,              # ldr x9, [x23, #0xad8]     commPagePtr = second 4 KB page; the first one is what 64-bit programs read
         0xd140052a, 0xd280800b,  # the rest is the 6S cave: copy 0x400 bytes down a page, then clear USER_TIMEBASE and APPROX_TIME_SUPPORTED
         0xf840852c, 0xf800854c, 0xf100216b, 0x54ffffa1, 0xd110014a, 0x3902415f, 0x3903215f]
words += adrp_add(CAVE + 4 * len(words), 0, STR); words.append(b(CAVE + 4 * len(words), HOOK + 4))
k.cave(CAVE, words, "commpage mirror cave")
k.patch(HOOK, 0x30aaad20, b(HOOK, CAVE), "commpage mirror hook")
k.patch(0xfffffff00741df70, 0x54000140, b(0, 40), "shared region on any volume")
k.patch(0xfffffff00740a4b8, 0x540007e1, b(0, 0x100), "any dynamic linker path")
k.patch(0xfffffff0064ac258, 0x320003e0, 0x52800000, "AMFI mmap library validation -> allow")
ns = 2 * 1000000
k.patch(0xfffffff006692cfc, 0x52a77341, 0x52a00001 | (ns >> 16) << 5, "fence timeout hi")
k.patch(0xfffffff006692d00, 0x72994001, 0x72800001 | (ns & 0xffff) << 5, "fence timeout lo")
k.patch(0xfffffff006692d50, 0x94000ec9, 0xd503201f, "fence log -> nop")
k.patch(0xfffffff00668e650, 0x94000023, 0xd503201f, "fence dump -> nop")
open(sys.argv[2], "wb").write(k.b)
