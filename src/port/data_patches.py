#!/usr/bin/env python3
# Port the two DATA patches: Sandbox platform_sandbox op_table (content-search the blob),
# and sysent[365] nosys->enosys (pointer-sequence locate the table).
import sys, struct
import numpy as np
from doublesix_port_lib import Img, Mapper

S = Img(sys.argv[1]); T = Img(sys.argv[2])
print("building map...", file=sys.stderr); M = Mapper(S, T)

# ---------- 1. Sandbox platform_sandbox blob ----------
BLOB69, BLOB_LEN = 0xfffffff006301fc0, 6217
OPS = [("op13", 0x24, 0x00ed00ee, 0x00ed00f9),
       ("op94", 0xc4, 0x00b600f9, 0x00f900f9),
       ("op95", 0xc8, 0x00f900b4, 0x00f900f9)]
print("=== Sandbox platform_sandbox blob ===")
fo = S.v2f(BLOB69); blob = S.b[fo:fo+BLOB_LEN]
for nm,off,orig,new in OPS:
    cur = S.u32(BLOB69+off)
    print(f"  n69 {nm} @ blob+{off:#x}: {cur:#010x} (expect {orig:#010x}) {'OK' if cur==orig else 'MISS'}")
# search n61 for a long unique window of the blob (avoid the very start)
win = blob[0x100:0x100+160]
hits = []
start = 0
tb = T.b
while True:
    i = tb.find(win, start)
    if i < 0: break
    hits.append(i - 0x100); start = i + 1
print(f"  blob window matches in n61: {len(hits)}")
if len(hits) == 1:
    blob61_fo = hits[0]; blob61 = T.f2v(blob61_fo)
    full_ok = tb[blob61_fo:blob61_fo+BLOB_LEN] == blob
    print(f"  blob61 base {blob61:#x} (seg {T.seg_of(blob61)[0]})  full-blob identical: {full_ok}")
    print(f"  ALLOW node 0xf9 @ blob+0x7c8: n69 {S.b[S.v2f(BLOB69+0x7c8)]:#04x} / n61 {tb[blob61_fo+0x7c8]:#04x}")
    for nm,off,orig,new in OPS:
        cur61 = T.u32(blob61+off)
        print(f"  n61 {nm} @ {blob61+off:#x}: cur {cur61:#010x} -> new {new:#010x}  {'OK' if cur61==orig else 'MISMATCH'}")

# ---------- 2. sysent[365] nosys -> enosys ----------
print("\n=== sysent[365] nosys -> enosys ===")
SYSENT365_69 = 0xfffffff007068830   # sy_call slot of entry 365
ENT = 0x18
NOSYS69, ENOSYS69 = 0xfffffff0073bbb88, 0xfffffff0073bbb68
base69 = SYSENT365_69 - 365*ENT
print(f"  n69 ptr @0x...68830 = {S.u64(SYSENT365_69):#x} (nosys expect {NOSYS69:#x})")
nosys61, enosys61 = M.map_va(NOSYS69), M.map_va(ENOSYS69)
print(f"  nosys  n69 {NOSYS69:#x} -> n61 {nosys61 and hex(nosys61)}  (masked eq: {S.mword(NOSYS69)==T.mword(nosys61)})")
print(f"  enosys n69 {ENOSYS69:#x} -> n61 {enosys61 and hex(enosys61)} (masked eq: {S.mword(ENOSYS69)==T.mword(enosys61)})")
# expected n61 sy_call pointers for a window of entries; find table base by sliding over __DATA_CONST
LO, HI = 350, 380
exp = []
for i in range(LO, HI):
    p69 = S.u64(base69 + i*ENT); exp.append(M.map_va(p69) if p69 else None)
# candidate region: n61 __DATA_CONST
dc = next(s for s in T.seg if s[0]=="__DATA_CONST")
seg_fo, seg_sz, seg_vm = dc[3], dc[4], dc[1]
region = T.b[seg_fo:seg_fo+seg_sz]
cands = []
for o in range(0, seg_sz - (HI-LO)*ENT, 8):
    ok = True
    for k,e in enumerate(exp):
        if e is None: continue
        v = struct.unpack_from("<Q", region, o + k*ENT)[0]
        if v != e: ok = False; break
    if ok:
        cands.append(o)
print(f"  table-window candidates in n61 __DATA_CONST: {len(cands)}")
if len(cands) == 1:
    o0 = cands[0]; entry0_vm = seg_vm + o0  # VA of entry LO sy_call
    base61 = entry0_vm - LO*ENT
    s365 = base61 + 365*ENT
    cur = T.u64(s365)
    print(f"  n61 sysent base {base61:#x}; entry365 sy_call @ {s365:#x} = {cur:#x} (nosys61 {nosys61:#x}) {'OK' if cur==nosys61 else 'MISMATCH'}")
    print(f"  PATCH n61: u64 @ {s365:#x}  {nosys61:#x} -> {enosys61:#x}  (or low u32 @ {s365:#x}: {nosys61&0xffffffff:#010x} -> {enosys61&0xffffffff:#010x})")
