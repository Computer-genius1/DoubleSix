#!/usr/bin/env python3
# Display chain for iPhone 6 (n61): p26 scanout + lock_surface, IOMFB swap translator,
# IOMFB sel=3 default, IOMFB sel=9 VSync redirect. Applied on top of the checkpoint kernel.
# usage: python3 display_patch.py <n69.raw> <n61.raw> <checkpoint_in.raw> <out.raw> <se_patch_source.py>
import sys, struct, re, hashlib
from doublesix_port_lib import Img, Mapper

S = Img(sys.argv[1]); T = Img(sys.argv[2]); M = Mapper(S, T)
buf = bytearray(open(sys.argv[3], "rb").read())
OUT, SRC = sys.argv[4], sys.argv[5]
errors = []
def chk(c, m):
    if not c: errors.append(m)
def foff(va): return T.v2f(va)
def u32(va): return struct.unpack_from("<I", buf, foff(va))[0]
def u64(va): return struct.unpack_from("<Q", buf, foff(va))[0]
def p32(va, w): struct.pack_into("<I", buf, foff(va), w)
def p64(va, w): struct.pack_into("<Q", buf, foff(va), w)
def sx(v, b): return v - (1 << b) if v >> (b-1) else v
def b_enc(src, dst, link=False):
    return (0x94000000 if link else 0x14000000) | (((dst - src) >> 2) & 0x3ffffff)

# ---- cave bodies, parsed from the se source (not retyped) ----
def cave_words(name):
    i = src_text.index('"' + name + '"')
    start = src_text.rfind("write_cave(", 0, i)
    lb = src_text.index("[", start)
    rb = src_text.rfind("]", 0, i)
    body = "\n".join(re.sub(r"#.*", "", ln) for ln in src_text[lb:rb].splitlines())
    return [int(x, 16) for x in re.findall(r"(?<![0-9a-fA-F])0x[0-9a-fA-F]{8}(?![0-9a-fA-F])", body)]
src_text = open(SRC, encoding="utf-8").read()
SW, SEL3, SEL9 = cave_words("iomfb_swap_cave"), cave_words("iomfb_sel3_cave"), cave_words("iomfb_sel9_vsync_cave")
SW69, SEL3_69, SEL9_69 = 0xfffffff006e528c0, 0xfffffff006e52980, 0xfffffff006e529c0
chk(len(SW)*4 <= SEL3_69 - SW69, f"swap cave {len(SW)} words overflows its slot")
chk(len(SEL3)*4 <= SEL9_69 - SEL3_69, "sel3 cave overflows its slot")
chk(len(SEL9) == 5, f"sel9 cave has {len(SEL9)} words, expected 5")

# ---- target block in n61: free run in __PLK_TEXT_EXEC ----
B = 0xfffffff006e54070                  # 16-aligned start of the 4069-word zero run in n61
SHIFT = B - SW69
def n61_of_n69_cave(va): return va + SHIFT
BLK_LO, BLK_HI = SW69, SEL9_69 + len(SEL9)*4

def relocate(body, base69):
    out = []
    for i, w in enumerate(body):
        va69 = base69 + i*4
        va61 = va69 + SHIFT
        if (w & 0x7c000000) == 0x14000000 or (w & 0xfc000000) == 0x94000000:
            tgt = va69 + sx(w & 0x3ffffff, 26)*4
            if BLK_LO <= tgt < BLK_HI:
                out.append(w)                     # intra-block: uniform shift keeps offset
            else:
                t61 = M.map_va(tgt); chk(t61 is not None, f"no map for exit {tgt:#x}")
                out.append(b_enc(va61, t61, (w & 0xfc000000) == 0x94000000))
        elif (w & 0x9f000000) in (0x90000000, 0x10000000) or (w & 0x3b000000) == 0x18000000:
            chk(False, f"pc-relative non-branch word {w:#010x} in cave at {va69:#x}: not relocatable blind")
            out.append(w)
        else:
            out.append(w)
    return out

SW61 = relocate(SW, SW69)
SEL3_61 = relocate(SEL3, SEL3_69)
SEL9_61 = relocate(SEL9, SEL9_69)
CAVE_SWAP61, CAVE_SEL3_61, CAVE_SEL9_61 = B, B + (SEL3_69 - SW69), B + (SEL9_69 - SW69)

# ---- sites ----
# 1. p26 A1 iomfb_pa: b.eq -> nop ; 2. p26 A2 lock_surface b.ne -> b.lo (n69 VAs from file offsets)
A1_69, A2_69 = 0xfffffff00654711c, 0xfffffff0064d6f7c
A1_61, A2_61 = M.map_va(A1_69), M.map_va(A2_69)
chk(A1_61 and u32(A1_61) == 0x54000080, f"A1 @ {A1_61 and hex(A1_61)} = {A1_61 and hex(u32(A1_61))}")
chk(A2_61 and u32(A2_61) == 0x54000801, f"A2 @ {A2_61 and hex(A2_61)} = {A2_61 and hex(u32(A2_61))}")
# 3. IOMFB swap hook (n69 0x6534b74) and sel3 hook (0x6534b00): branch into the caves
SWAP_HOOK69, SEL3_HOOK69 = 0xfffffff006534b74, 0xfffffff006534b00
SWAP_HOOK61, SEL3_HOOK61 = M.map_va(SWAP_HOOK69), M.map_va(SEL3_HOOK69)
chk(SWAP_HOOK61 and u32(SWAP_HOOK61) == 0x7108811f, "swap hook word")
chk(SEL3_HOOK61 and u32(SEL3_HOOK61) == 0xf9401268, "sel3 hook word")
# 4. IOMFB sMethods (located by fn-pointer sequence): base61 = 0xfffffff006f72a88 (verified below)
SM61 = 0xfffffff006f72a88
SEL3_INS61 = SM61 + 3*24 + 8            # value 2 -> 0xffffffff
SEL9_FN61 = SM61 + 9*24                 # function pointer -> sel9 cave
chk(u32(SEL3_INS61) == 2, f"sel3 ins {SEL3_INS61:#x} = {u32(SEL3_INS61):#x}, expected 2")
chk(u64(SEL9_FN61) == M.map_va(0xfffffff006534acc), f"sel9 fn {u64(SEL9_FN61):#x}")
# zero space
for base, words in ((CAVE_SWAP61, SW61), (CAVE_SEL3_61, SEL3_61), (CAVE_SEL9_61, SEL9_61)):
    for i in range(len(words)):
        chk(u32(base+i*4) == 0, f"cave slot {base+i*4:#x} not empty")

if errors:
    print("PREFLIGHT FAILED, nothing written:", file=sys.stderr)
    for e in errors: print("  -", e, file=sys.stderr)
    sys.exit(1)

# ---- apply ----
p32(A1_61, 0xd503201f)
p32(A2_61, 0x54000803)
for i, w in enumerate(SW61): p32(CAVE_SWAP61+i*4, w)
for i, w in enumerate(SEL3_61): p32(CAVE_SEL3_61+i*4, w)
for i, w in enumerate(SEL9_61): p32(CAVE_SEL9_61+i*4, w)
p32(SWAP_HOOK61, b_enc(SWAP_HOOK61, CAVE_SWAP61))
p32(SEL3_HOOK61, b_enc(SEL3_HOOK61, CAVE_SEL3_61))
p32(SEL3_INS61, 0xffffffff)
p64(SEL9_FN61, CAVE_SEL9_61)

# ---- verify ----
chk(u32(A1_61) == 0xd503201f and u32(A2_61) == 0x54000803, "post A1/A2")
chk(u32(SWAP_HOOK61) == b_enc(SWAP_HOOK61, CAVE_SWAP61), "post swap hook")
chk(u32(SEL3_HOOK61) == b_enc(SEL3_HOOK61, CAVE_SEL3_61), "post sel3 hook")
chk(u32(SEL3_INS61) == 0xffffffff, "post sel3 ins")
chk(u64(SEL9_FN61) == CAVE_SEL9_61, "post sel9")
if errors:
    print("POST-VERIFY FAILED", file=sys.stderr)
    for e in errors: print("  -", e, file=sys.stderr)
    sys.exit(2)

open(OUT, "wb").write(bytes(buf))
print(f"display block at n61 {B:#x} (shift {SHIFT:#x}); swap cave {CAVE_SWAP61:#x} ({len(SW61)}w), "
      f"sel3 {CAVE_SEL3_61:#x} ({len(SEL3_61)}w), sel9 {CAVE_SEL9_61:#x} ({len(SEL9_61)}w)")
print(f"A1 {A1_61:#x}  A2 {A2_61:#x}  swap hook {SWAP_HOOK61:#x}  sel3 hook {SEL3_HOOK61:#x}  sMethods {SM61:#x}")
print(f"wrote {OUT}  sha256 {hashlib.sha256(bytes(buf)).hexdigest()}")
