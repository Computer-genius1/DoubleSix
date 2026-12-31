#!/usr/bin/env python3
# Anchor each device-site through the n69->n61 mapper, then compare mnemonic sequences +-16 insns.
# Mnemonic match ~100% = same code shape at that site. Independent of the window-delta measure.
import re, sys, collections
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from doublesix_port_lib import Img, Mapper
md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
S = Img(sys.argv[1]); T = Img(sys.argv[2]); M = Mapper(S, T)
def mn(I, va, n):
    fo = I.v2f(va)
    if fo is None: return None
    return [i.mnemonic for i in md.disasm(I.b[fo:fo+n*4], va)]
rows = [l.split() for l in open(sys.argv[3]) if l[:1] not in ("f","\n")]
seen=set()
for r in rows:
    if len(r) < 4 or not r[2].startswith("0xfffffff0"): continue
    fn, va = r[0], int(r[2],16)
    if va in seen or fn in ("file",): continue
    seen.add(va)
    if S.u32(va)==0: continue
    t61 = M.map_va(va)
    if t61 is None: print(f"{fn:9} {va:#x}  no-map"); continue
    a = mn(S, va-64, 33); b = mn(T, t61-64, 33)
    if a is None or b is None: print(f"{fn:9} {va:#x}  out-of-seg"); continue
    m = sum(x==y for x,y in zip(a,b))
    print(f"{fn:9} {va:#x} -> {t61:#x}  shape {m/33:5.2f}  {' '.join(r[4:])[:55]}")
