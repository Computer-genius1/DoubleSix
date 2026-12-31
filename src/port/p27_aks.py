#!/usr/bin/env python3
# Apply the adapted p27 AppleKeyStore externalMethod shim to the n61 srfix boot kernel.
# Hook @0xfffffff006a2cff0 (ldr x8,[x22,#0xd8]) -> b cave. The cave (clang-assembled, cave_words.json)
# checks the selector (w23) and for sels 0/1/7/17/23 writes the canned output into args (x20) and
# returns 0 via the handler's own L_12c epilogue (x21=0); other selectors re-do the hooked insn and
# continue. No SEP needed -> securityd/lockdownd/backboardd stop deadlocking.
# usage: python3 p27_aks.py <n61_srfix.raw> <out.raw>
import sys, json, struct, hashlib
from doublesix_port_lib import Img

HOOK   = 0xfffffff006a2cff0   # ldr x8,[x22,#0xd8]
HOOK_ORIG = 0xf9406ec8
CONT   = 0xfffffff006a2cff4   # fall-through: continue original flow (brk #1 placeholder)
L12C   = 0xfffffff006a2d12c   # success/error epilogue returning x21 (brk #2 placeholder)
BRK1, BRK2 = 0xd4200020, 0xd4200040

CAVE = json.load(open("cave_words.json"))
assert CAVE[10]==BRK1 and CAVE[31]==BRK2, "brk markers moved; re-check cave layout"

T = Img(sys.argv[1]); OUT = sys.argv[2]
buf = bytearray(T.b)
def u32(va): return struct.unpack_from("<I", buf, T.v2f(va))[0]
def put32(va, w): struct.pack_into("<I", buf, T.v2f(va), w)
def enc_b(src, dst):
    off = (dst - src) >> 2
    assert -(1<<25) <= off < (1<<25), "branch out of range"
    return 0x14000000 | (off & 0x3ffffff)
errors=[]
def chk(c,m):
    if not c: errors.append(m)

need = len(CAVE)   # 32 words
# find a 16-aligned zero cave (need+1 guard) in __TEXT_EXEC, past the foundation caves
cave=None
for nm,vm,vs,fo,fs in T.seg:
    if nm!="__TEXT_EXEC": continue
    va=(max(vm,0xfffffff0075089a0)+15)&~15; end=vm+fs
    while va+(need+1)*4<=end:
        if all(u32(va+i*4)==0 for i in range(need+1)): cave=va; break
        va+=16
    if cave: break
chk(cave is not None,"no zero cave in __TEXT_EXEC")
chk(u32(HOOK)==HOOK_ORIG, f"hook {HOOK:#x} is {u32(HOOK):#010x}, expected {HOOK_ORIG:#010x}")

if errors:
    print("PREFLIGHT FAILED:", *("\n  - "+e for e in errors)); sys.exit(1)

# resolve the two external branches in the cave body
words=list(CAVE)
words[10]=enc_b(cave+10*4, CONT)
words[31]=enc_b(cave+31*4, L12C)
hook_new=enc_b(HOOK, cave)
print(f"cave @ {cave:#x} ({need} words)")
print(f"  +0x28 CONT -> {CONT:#x}: {words[10]:#010x}")
print(f"  +0x7c L12C -> {L12C:#x}: {words[31]:#010x}")
print(f"hook {HOOK:#x}: {HOOK_ORIG:#010x} -> {hook_new:#010x} (b {cave:#x})")

# apply
for i,wd in enumerate(words): put32(cave+i*4, wd)
put32(HOOK, hook_new)
# post-verify
for i,wd in enumerate(words): chk(u32(cave+i*4)==wd, f"post cave +{i}")
chk(u32(HOOK)==hook_new,"post hook")
# sanity: CONT/L12C targets decode to the intended addresses
def btgt(va,w): off=w&0x3ffffff; off-=(1<<26) if off>>25 else 0; return va+off*4
chk(btgt(HOOK,hook_new)==cave,"hook target"); chk(btgt(cave+40,words[10])==CONT,"cont target")
chk(btgt(cave+124,words[31])==L12C,"l12c target")
if errors:
    print("POST-VERIFY FAILED:", *("\n  - "+e for e in errors)); sys.exit(2)

changed=sum(1 for a,b in zip(T.b,buf) if a!=b)
open(OUT,"wb").write(bytes(buf))
print(f"changed {changed} bytes (expect {(need+1)*4}); sha256 {hashlib.sha256(buf).hexdigest()[:16]}")
print(f"wrote {OUT}")
