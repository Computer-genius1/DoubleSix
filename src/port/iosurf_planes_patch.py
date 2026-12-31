#!/usr/bin/env python3
# Port of the SE/6S p28 'iosurf_planes' patch (IOSurfaceClient::get_info iOS 6 0x28-stride
# planes cave, Round 9 / p29_r9) to iPhone 6 (n61).
# SE source: ../Skeuse/tools/patch_kernelcache_p28.py:626-656.
#
# get_info emits each surface plane descriptor; iOS 6 planes[] use stride 0x28 (uint64
# plane_shared_ro @+0, plane info @+8, u32 pad @+0x24) vs iOS 10's 0x1c. Without the cave the
# iOS 6 userland reads bytesPerRow/offset at the wrong offset -> wrong stride -> "random lines /
# wrap" once SpringBoard composites live. The loop runs once per plane (>=1), so single-plane UI
# surfaces are covered too. Cave is position-independent (only the intra-cave `b.ne 1b`), so it is
# copied verbatim to a free n61 slot with no relocation.
#   usage: python3 iosurf_planes_patch.py <in.raw> <out.raw>
import sys, struct, hashlib
from doublesix_port_lib import Img
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

IN, OUT = sys.argv[1], sys.argv[2]
T = Img(IN)
buf = bytearray(T.b)
md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
def foff(va): return T.v2f(va)
def u32(va): return struct.unpack_from("<I", buf, foff(va))[0]
def p32(va, w): struct.pack_into("<I", buf, foff(va), w)
def b_enc(src, dst): return 0x14000000 | (((dst - src) >> 2) & 0x3ffffff)

HOOK  = 0xfffffff00668f64c   # n61 IOSurfaceClient::get_info = Mapper(n69 0xfffffff0064d264c)
CAVE  = 0xfffffff006e54190   # free __PLK_TEXT_EXEC zero slot after the display block (..0xe54184)
STOCK = 0xf9406529           # ldr x9,[x9,#0xc8] (the overwritten insn; also the cave's first insn)
WORDS = [0xF9406529, 0xF940042C, 0x9101202A, 0xF900014C, 0xA940352B, 0xA900B54B,
         0x2942352B, 0x2903354B, 0xB940192B, 0xB900214B, 0xB900255F, 0x91014129,
         0x9100A14A, 0x71000508, 0x54FFFEA1, 0xD65F03C0]

err = []
def chk(c, m):
    if not c: err.append(m)

# Mapper cross-check (re-derive the hook from n69 if the reference raw is present)
try:
    from doublesix_port_lib import Mapper
    h = Mapper(Img("n69.raw"), T).map_va(0xfffffff0064d264c)
    chk(h == HOOK, f"Mapper hook {h and hex(h)} != hardcoded {HOOK:#x}")
except FileNotFoundError:
    print("note: n69.raw absent, skipping Mapper cross-check")

# preflight
chk(foff(HOOK) is not None, "hook va not in any segment")
chk(u32(HOOK) == STOCK, f"hook @ {HOOK:#x} = {u32(HOOK):#x}, expected {STOCK:#x} (already patched / wrong kernel?)")
for i in range(len(WORDS)):
    chk(u32(CAVE + i*4) == 0, f"cave slot {CAVE+i*4:#x} not empty = {u32(CAVE+i*4):#x}")
chk(abs(CAVE - HOOK) < (1 << 27), "hook->cave out of B range")
if err:
    print("PREFLIGHT FAILED, nothing written:", file=sys.stderr)
    for e in err: print("  -", e, file=sys.stderr)
    sys.exit(1)

# apply: write the cave, then redirect the hook into it
for i, w in enumerate(WORDS): p32(CAVE + i*4, w)
p32(HOOK, b_enc(HOOK, CAVE))

# post-verify + disassembly self-check
for i, w in enumerate(WORDS): chk(u32(CAVE + i*4) == w, f"post cave +{i*4:#x}")
chk(u32(HOOK) == b_enc(HOOK, CAVE), "post hook word")
dh = list(md.disasm(struct.pack("<I", u32(HOOK)), HOOK))
chk(bool(dh) and dh[0].mnemonic == "b" and int(dh[0].op_str.lstrip('#'), 16) == CAVE,
    f"hook must be `b {CAVE:#x}`, got {dh and (dh[0].mnemonic + ' ' + dh[0].op_str)}")
chk(u32(CAVE) == STOCK, "cave[0] must redo ldr x9,[x9,#0xc8]")
chk(u32(CAVE + 15*4) == 0xD65F03C0, "cave must end in ret")
# the branch inside the cave must land on the loop top (cave+0xc)
dbne = list(md.disasm(struct.pack("<I", u32(CAVE + 14*4)), CAVE + 14*4))
chk(bool(dbne) and dbne[0].mnemonic == "b.ne" and int(dbne[0].op_str.lstrip('#'), 16) == CAVE + 0xc,
    f"cave b.ne must target {CAVE+0xc:#x}")
if err:
    print("POST-VERIFY FAILED", file=sys.stderr)
    for e in err: print("  -", e, file=sys.stderr)
    sys.exit(2)

open(OUT, "wb").write(bytes(buf))
print(f"iosurf_planes: hook {HOOK:#x} -> b {CAVE:#x} ({len(WORDS)}-word cave); 1 word + {len(WORDS)} words changed")
print(f"wrote {OUT}  sha256 {hashlib.sha256(bytes(buf)).hexdigest()}")
