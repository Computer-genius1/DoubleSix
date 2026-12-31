#!/usr/bin/env python3
# Locate n61 commpage_populate patch points by fixed anchors (window-scan failed: A8 code differs).
import sys, struct
import numpy as np
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from doublesix_port_lib import Img
MD = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
S = Img(sys.argv[1]); T = Img(sys.argv[2])

MOVN = 0x1297ffe1      # mov w1, #0xffff4000  (commpage map-size/addr setup)
ADD  = 0x8b090108      # add x8, x8, x9       (commpage ptr; the hook point)

def find(img, word, segname="__TEXT_EXEC"):
    s = img.seg_of(0xfffffff0070cb694) if segname is None else next(x for x in img.seg if x[0]==segname)
    fo, sz, vm = s[3], s[4], s[1]
    arr = np.frombuffer(img.b[fo:fo+sz//4*4], dtype="<u4")
    return [vm + int(i)*4 for i in np.where(arr==word)[0]]

def dump(img, va, n=20, lbl=""):
    print(f"  --- {lbl} {va:#x} ---")
    fo = img.v2f(va)
    for i in MD.disasm(img.b[fo:fo+n*4], va):
        w = struct.unpack_from("<I", img.b, img.v2f(i.address))[0]
        print(f"    {i.address:#x}: {w:08x}  {i.mnemonic} {i.op_str}")

print("MOVN(mov w1,#0xffff4000) sites: n69=%r" % [hex(x) for x in find(S,MOVN)])
m61 = find(T, MOVN); print("                              n61=%r" % [hex(x) for x in m61])
print("ADD(add x8,x8,x9) near-commpage sites: n69=%r" % [hex(x) for x in find(S,ADD) if 0xfffffff0070cb000<=x<0xfffffff0070cc000])

print("\nn69 commpage_populate patch region:")
dump(S, 0xfffffff0070cb688, 16, "n69")

# n61: pair of MOVN within 0x20 of each other = commpage map setup
pairs = [a for i,a in enumerate(m61) for b2 in m61 if a<b2<=a+0x20]
print("\nn61 MOVN pairs (within 0x20):", [hex(x) for x in pairs])
for a in pairs:
    dump(T, a-0xc, 20, "n61 cand")

# ---- finalize commpage patch on n61 ----
def enc_b(src,dst): return 0x14000000 | (((dst-src)>>2)&0x3ffffff)
map1_61, map2_61, hook61 = 0xfffffff0070d78dc, 0xfffffff0070d78f0, 0xfffffff0070d7904
CAVE61 = 0xfffffff007508980   # next 16-aligned slot after the mmap cave block
# verify the three sites hold the expected n61 words
print("\n=== commpage finalized (n61) ===")
for nm,va,exp,new in [("map1",map1_61,0x1297ffe1,0x129fffe1),("map2",map2_61,0x1297ffe1,0x129fffe1),
                      ("hook",hook61,0x8b090108,enc_b(hook61,CAVE61))]:
    print(f"  {nm} @ {va:#x}: cur {T.u32(va):#010x} {'OK' if T.u32(va)==exp else 'MISS'} -> new {new:#010x}")
cave = [0x8b090108, 0x91400508, enc_b(CAVE61+8, hook61+4)]  # add x8,x8,x9 ; add x8,x8,#0x1000 ; b back to hook+4
print(f"  cave @ {CAVE61:#x}: " + " ".join("%08x"%x for x in cave) + f"  (b back -> {hook61+4:#x})")
