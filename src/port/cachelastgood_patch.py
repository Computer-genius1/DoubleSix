#!/usr/bin/env python3
# Display cache-last-good patch for n61 (A8). Evidence: fill-off boot => steady (no flicker) =>
# the ~60Hz black<->good flicker is the fill driving CA commits that, on the in-between ticks, hit a
# NULL surface in the swap path -> plane DISABLED -> black. Root: RELEASE (FUN_693b7e0) zeroes
# swapObj[0x20+p*8] but leaves the valid-mask [0x148] set, so both the surface selector FUN_693b94c
# and the readiness FUN_693ef44 return a null surface (C2) even though last-good persists at pipe[0x758].
# Fix: in BOTH functions, when the selected surface loads as 0, fall back to pipe[0x758 + plane*8]
# (last-good). Covers which-ever of reg 0x2028 (FUN_e292f0, from selector) or reg 0x1038 (from readiness)
# is the HW master-enable. Two code-caves in __PLK_TEXT_EXEC tail padding; no shared state touched
# (retire/persist of [0x758] unchanged). Dims on C2 are intact (RELEASE doesn't clear them) so readiness
# returns ready once the surface is non-null.
# usage: python3 cachelastgood_patch.py <in_payload.raw> <out_payload.raw>
import sys, struct, hashlib
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

IN, OUT = sys.argv[1], sys.argv[2]

# VAs
SEL_SITE   = 0xfffffff00693b994   # selector: ldr x0,[x8]   (replace with b CAVE1)
RDY_SITE   = 0xfffffff00693ef90   # readiness: ldr x8,[x8]  (replace with b CAVE2)
RDY_REENTRY= 0xfffffff00693ef94   # readiness resumes here after CAVE2
CAVE1_VA   = 0xfffffff006e544ac   # __PLK_TEXT_EXEC tail padding (15188 zero bytes)
CAVE2_VA   = CAVE1_VA + 7*4

# VA -> file offset: these functions/padding are in __PLK_TEXT_EXEC; fo = VA - 0x6408000 + 0x8e4000
def v2f(va): return va - 0xfffffff006408000 + 0x8e4000
SEL_FO, RDY_FO, CAVE1_FO, CAVE2_FO = map(v2f, (SEL_SITE, RDY_SITE, CAVE1_VA, CAVE2_VA))

def Bbr(src, dst):  # unconditional B
    off = dst - src
    assert off % 4 == 0 and -(1<<27) <= off < (1<<27), f"branch out of range {off:#x}"
    return 0x14000000 | ((off >> 2) & 0x3ffffff)

# CAVE1 (selector): on null, return pipe[0x758+plane*8]. entry x0=pipe,w1=plane,x8=sel-addr
CAVE1 = [0xf9400109,  # ldr  x9,[x8]
         0xB5000089,  # cbnz x9,#+0x10  -> mov x0,x9
         0x2a0103ea,  # mov  w10,w1
         0x8b0a0c0a,  # add  x10,x0,x10,lsl#3
         0xf943ad49,  # ldr  x9,[x10,#0x758]
         0xaa0903e0,  # mov  x0,x9
         0xd65f03c0]  # ret
# CAVE2 (readiness): on null, x8=pipe[0x758+plane*8], then resume at RDY_REENTRY
CAVE2 = [0xf9400108,  # ldr  x8,[x8]
         0xB5000068,  # cbnz x8,#+0xC  -> b RDY_REENTRY
         0x8b214c0d,  # add  x13,x0,w1,uxtw#3
         0xf943ada8,  # ldr  x8,[x13,#0x758]
         Bbr(CAVE2_VA + 4*4, RDY_REENTRY)]

cave1b = b''.join(struct.pack('<I', w) for w in CAVE1)
cave2b = b''.join(struct.pack('<I', w) for w in CAVE2)
p1 = struct.pack('<I', Bbr(SEL_SITE, CAVE1_VA))
p2 = struct.pack('<I', Bbr(RDY_SITE, CAVE2_VA))

orig = open(IN, "rb").read()
buf = bytearray(orig)

# preflight
assert bytes(buf[SEL_FO:SEL_FO+4])  == bytes.fromhex("000140f9"), "selector site not ldr x0,[x8]"
assert bytes(buf[RDY_FO:RDY_FO+4])  == bytes.fromhex("080140f9"), "readiness site not ldr x8,[x8]"
assert bytes(buf[CAVE1_FO:CAVE1_FO+len(cave1b)+len(cave2b)]) == b"\x00"*(len(cave1b)+len(cave2b)), "cave not zero padding"

# apply
buf[SEL_FO:SEL_FO+4] = p1
buf[RDY_FO:RDY_FO+4] = p2
buf[CAVE1_FO:CAVE1_FO+len(cave1b)] = cave1b
buf[CAVE2_FO:CAVE2_FO+len(cave2b)] = cave2b

# verify writes + size
assert len(buf) == len(orig), "size changed"
# self-check: changed bytes only in the four regions
allowed = set(range(SEL_FO, SEL_FO+4)) | set(range(RDY_FO, RDY_FO+4)) \
        | set(range(CAVE1_FO, CAVE1_FO+len(cave1b))) | set(range(CAVE2_FO, CAVE2_FO+len(cave2b)))
diff = set(i for i in range(len(orig)) if orig[i] != buf[i])
assert diff and diff <= allowed, f"unexpected changed bytes: {sorted(hex(d) for d in list(diff-allowed))[:8]}"

# decode-check: every patched/cave instruction reads back as intended, and branch targets land right
md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
def dis1(off, va): return next(md.disasm(bytes(buf[off:off+4]), va))
i = dis1(SEL_FO, SEL_SITE); assert i.mnemonic=="b" and int(i.op_str.lstrip('#'),16)==CAVE1_VA, f"P1 {i.mnemonic} {i.op_str}"
i = dis1(RDY_FO, RDY_SITE); assert i.mnemonic=="b" and int(i.op_str.lstrip('#'),16)==CAVE2_VA, f"P2 {i.mnemonic} {i.op_str}"
print("PATCH1 @%#x: b %#x  OK" % (SEL_SITE, CAVE1_VA))
print("PATCH2 @%#x: b %#x  OK" % (RDY_SITE, CAVE2_VA))
print("CAVE1 (selector) @%#x:" % CAVE1_VA)
for ins in md.disasm(cave1b, CAVE1_VA): print(f"   {ins.address:#x}: {ins.mnemonic}\t{ins.op_str}")
print("CAVE2 (readiness) @%#x:" % CAVE2_VA)
for ins in md.disasm(cave2b, CAVE2_VA): print(f"   {ins.address:#x}: {ins.mnemonic}\t{ins.op_str}")
# confirm CAVE2 tail branch lands exactly at readiness re-entry
last = list(md.disasm(cave2b, CAVE2_VA))[-1]
assert last.mnemonic=="b" and int(last.op_str.lstrip('#'),16)==RDY_REENTRY, "CAVE2 re-entry wrong"
# confirm CAVE1 cbnz skips to its mov x0,x9 (i6)
cb = list(md.disasm(cave1b, CAVE1_VA))[1]
assert cb.mnemonic=="cbnz" and int(cb.op_str.split('#')[-1],16)==CAVE1_VA+5*4, "CAVE1 cbnz target wrong"

open(OUT, "wb").write(bytes(buf))
print(f"\nwrote {OUT}  (+{len(diff)} bytes changed)  sha256 {hashlib.sha256(bytes(buf)).hexdigest()}")
