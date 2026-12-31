#!/usr/bin/env python3
"""AppleMetalGLRenderer was only shipped for the A9. It stores GL_RGB textures in 3-component Metal formats, which the A8 driver cannot upload
(it calls address 0: the game Driver, v22). Make each such format a copy of its 4-component twin; the swizzle still reads alpha as 1.
usage: patch_rgb.py AppleMetalGLRenderer      (in place, re-signs)"""
import os, struct, sys
p = sys.argv[1]; b = bytearray(open(p, "rb").read()); T = 0x1b5d0            # 40 bytes each: name, GL format, GL type, flags, Metal format, swizzle x4, caps
get = lambda i: list(struct.unpack_from("<10I", b, T + 40 * i))
E = [get(i) for i in range(155)]
for i in range(155, 166):
    e = get(i); assert e[3] & 0x8000 and 0x12c <= e[4] <= 0x145 and e[5:9] == [0, 1, 2, 5], (i, e)
    twin = [t for t in E if t[1:4] == [e[1], e[2], e[3] & ~0x8000] and t[5:] == [0, 1, 2, 3, e[9]]]
    assert len(twin) == 1, (i, e, twin)
    struct.pack_into("<2I", b, T + 40 * i + 12, twin[0][3], twin[0][4]); print(i, hex(e[4]), "->", hex(twin[0][4]))
open(p, "wb").write(b)
sys.exit(os.system(f"codesign -f -s - '{p}'") != 0)
