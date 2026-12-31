#!/usr/bin/env python3
"""patch_virtualaudio.py <VirtualAudio>: iPhone 5 sound routing on the iPhone 6 (the 6S's round 7 set; its r10 file is not in the repo).
In place, all sites or none; safe to repeat."""
import sys
SITES = [
    (0x20d3d9, ("4e343200", "4e363900"), "4e363100", "GetProductID: N42 slot -> N61, handled like the iPhone 5"),
    (0x8256c, ("90b5",), "7047", "InitializeANC -> return (its CS42L65 filter made creating the Codec device fail)"),
    (0x16d12, ("96e80700",), "00f04fbd", "Codec SetPropertyData: unsupported property -> return, not throw"),
    (0x17e9e8, ("a847",), "14e0", "MuteAllOutputs: skip reading the CS42L65-only master volume"),
]
d = bytearray(open(sys.argv[1], "rb").read())
for off, olds, new, what in SITES:
    n = len(new) // 2; cur = d[off:off + n].hex()
    if cur not in olds + (new,): sys.exit(f"0x{off:x}: unexpected {cur}, nothing written")
    d[off:off + n] = bytes.fromhex(new); print("already" if cur == new else "applied", what)
open(sys.argv[1], "wb").write(d)
