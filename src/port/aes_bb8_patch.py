#!/usr/bin/env python3
"""aes_bb8_patch.py IN OUT REPO_TOOLS (raw n61 kernel). Port of the 6S's p28 'aes_bb8': iOS 10 refuses hardware AES key 0xbb8 to every program, but iOS 6's own
fairplayd.N41 and absinthed (the phone's signature for Siri and the App Store) unwrap their data with it. Only these two, only as user mobile, get it back."""
import re, struct, sys
sys.dont_write_bytecode = True
from doublesix_port_lib import Img
src, dst, repo = sys.argv[1:]; sys.path.insert(0, repo)
from patch_kernelcache_p28 import asm, b, bl
s = open(f"{repo}/patch_kernelcache_p28.py").read()
code = re.search(r'k\.cave\(bb8_cave, asm\(bb8_cave, """(.*?)"""', s, re.S).group(1)
HOOK, CAVE = 0xfffffff0066d49d4, 0xfffffff006e54200
to = lambda f, d: (lambda pc: f(pc, d))
w = asm(CAVE, code, {"BACK": to(b, 0xfffffff0066d49d8), "GETUID": to(bl, 0xfffffff00737e198), "CURPROC": to(bl, 0xfffffff00743d154), "GETREF": to(bl, 0xfffffff0071c37c8),
    "GETPATH": to(bl, 0xfffffff0071c4600), "VPUT": to(bl, 0xfffffff0071c1b6c), "STRCMP": to(bl, 0xfffffff007172f18), "ALLOW": to(b, 0xfffffff0066d49e0), "DENY": to(b, 0xfffffff0066d4b24)})
w = w if isinstance(w, (bytes, bytearray)) else b"".join(struct.pack("<I", x) for x in w)
T = Img(src); k = bytearray(T.b); o, h = T.v2f(CAVE), T.v2f(HOOK)
assert not any(k[o:o + len(w) + 16]), "cave in use"; assert struct.unpack_from("<I", k, h)[0] == 0x512ee108, "unexpected hook"
k[o:o + len(w)] = w; struct.pack_into("<I", k, h, b(HOOK, CAVE)); open(dst, "wb").write(k); print(f"{len(w)} bytes at {CAVE:#x}")
