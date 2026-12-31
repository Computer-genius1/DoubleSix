#!/usr/bin/env python3
"""fix_mig2811.py <in.raw> <out.raw>: iOS 6 reads every driver's properties through MIG 2811, which iOS 10 stubs out as unsupported. Route it to the
working call, as the 6S does (Skeuse/tools/patch_kernelcache_se.py step 10). The first n61 attempt patched the wrong stub (0x...7112804); undo that."""
import struct, sys
d = bytearray(open(sys.argv[1], "rb").read()); TEXT = 0xFFFFFFF007004000   # __TEXT and __TEXT_EXEC map 1:1 from file offset 0
def w(va, old, new):
    o = va - TEXT; assert struct.unpack_from("<I", d, o)[0] == old, hex(va); struct.pack_into("<I", d, o, new)
table = struct.unpack_from("<Q", d, 0xFFFFFFF0070706C8 - 8 + 32 + 11 * 40 + 8 - TEXT)[0]
assert table == 0xFFFFFFF00716AFF8, "MIG table entry 2811 is elsewhere"
w(0xFFFFFFF00716AFF8, 0xA9BE4FF4, 0x14001B90)      # b 0xfffffff007171e38 (get_properties_bin handler)
w(0xFFFFFFF007112804, 0x14017D8D, 0xA9BE4FF4)      # restore the stock prologue
w(0xFFFFFFF0074D47A8, 0x1400000A, 0x1400000A)      # XML instead of binary output: already patched, must stay
open(sys.argv[2], "wb").write(d); print("mig2811 routed")
