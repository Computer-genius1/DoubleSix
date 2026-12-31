#!/usr/bin/env python3
# Port Skeuse patch p27 (AppleKeyStore externalMethod shim) from n69 -> the n61 srfix boot kernel.
# No SEP needed: shims AKS sels (0/1->0, 7->4, 17->3 no-passcode, 23->UUID) in-kernel, unblocking
# securityd/lockdownd/backboardd. P27_CAVE_OLD is position-independent (intra-cave rel branches + ret),
# so the body is placed verbatim; only the hook branch is re-encoded for the n61 cave address.
# usage: python3 p27_patch.py <n69.raw> <n61_srfix.raw> <out.raw>
import sys, struct
from doublesix_port_lib import Img, Mapper

HOOK69 = 0xfffffff006b03fac       # mov w0, #0x2c2 (the -536870206 AKS error our panic showed)
HOOK_ORIG = 0x52805840
P27_CAVE_OLD = [
    0x340003e1, 0x7100043f, 0x540003a0, 0x71001c3f, 0x54000100, 0x7100443f, 0x54000100, 0x71005c3f,
    0x540001a0, 0x52805840, 0x72bc0000, 0xd65f03c0, 0xd2800089, 0x14000002, 0xd2800069, 0xb9405048,
    0x340001e8, 0xf9402448, 0xb40001a8, 0xf9000109, 0x1400000b, 0xb9406048, 0x7100411f, 0x54fffe43,
    0xf9402c48, 0xb4fffe08, 0xd28a68a9, 0xf2ac20c9, 0xa9002509, 0x52800209, 0xb9006049, 0x52800000,
    0xd65f03c0,
]

S = Img(sys.argv[1]); T = Img(sys.argv[2]); OUT = sys.argv[3]
M = Mapper(S, T)
buf = bytearray(T.b)
def u32(va): return struct.unpack_from("<I", buf, T.v2f(va))[0]
def put32(va, w): struct.pack_into("<I", buf, T.v2f(va), w)
def enc_b(src, dst): return 0x14000000 | (((dst - src) >> 2) & 0x3ffffff)
errors = []
def chk(c, m):
    if not c: errors.append(m)

# 1) map the hook site; AppleKeyStore kext is byte-identical across n69/n61 (same 14D27 build)
chk(S.mword(HOOK69) == HOOK_ORIG and S.u32(HOOK69) == HOOK_ORIG, f"n69 hook not {HOOK_ORIG:#x}: {S.u32(HOOK69):#x}")
h61 = M.map_va(HOOK69)
chk(h61 is not None, "could not map hook VA to n61")
if h61 is not None:
    chk(u32(h61) == HOOK_ORIG, f"n61 hook {h61:#x} is {u32(h61):#010x}, expected {HOOK_ORIG:#010x}")

# 2) find a 16-aligned zero cave (>= len+2 words) in an executable n61 segment, after the known
#    foundation caves (which end ~0xfffffff007508990). Scan __TEXT_EXEC tail.
need = len(P27_CAVE_OLD)
cave61 = None
for nm, vm, vs, fo, fs in T.seg:
    if nm != "__TEXT_EXEC":
        continue
    base = max(vm, 0xfffffff0075089a0)                 # past foundation caves
    va = (base + 15) & ~15
    end = vm + fs
    while va + need * 4 <= end:
        if all(u32(va + i * 4) == 0 for i in range(need + 1)):   # +1 guard word
            cave61 = va; break
        va += 16
    if cave61: break
chk(cave61 is not None, "no zero cave found in n61 __TEXT_EXEC")

if errors:
    print("PREFLIGHT FAILED, nothing written:", file=sys.stderr)
    for e in errors: print("  -", e, file=sys.stderr)
    sys.exit(1)

hook_new = enc_b(h61, cave61)
print(f"hook n69 {HOOK69:#x} -> n61 {h61:#x}: {HOOK_ORIG:#010x} -> {hook_new:#010x} (b {cave61:#x})")
print(f"cave n61 {cave61:#x} ({need} words / {need*4} bytes)")

# 3) apply: body verbatim (position-independent), then the hook
for i, wd in enumerate(P27_CAVE_OLD): put32(cave61 + i * 4, wd)
put32(h61, hook_new)

# 4) post-verify
for i, wd in enumerate(P27_CAVE_OLD): chk(u32(cave61 + i * 4) == wd, f"post cave +{i}")
chk(u32(h61) == hook_new, "post hook")
if errors:
    print("POST-VERIFY FAILED", file=sys.stderr)
    for e in errors: print("  -", e, file=sys.stderr)
    sys.exit(2)

changed = sum(1 for a, b in zip(T.b, buf) if a != b)
open(OUT, "wb").write(bytes(buf))
print(f"changed {changed} bytes vs srfix (expect {(need+1)*4}: {need} cave words + 1 hook)")
print(f"wrote {OUT}")
