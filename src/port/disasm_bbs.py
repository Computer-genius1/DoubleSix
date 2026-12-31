#!/usr/bin/env python3
# Disassemble a thumb function in the armv7s dyld cache and flag call targets.
# usage: python3 -I disasm_bbs.py <cache> <va_hex> [count]
import sys, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

cache = open(sys.argv[1], "rb").read()
va = int(sys.argv[2], 16)
count = int(sys.argv[3]) if len(sys.argv) > 3 else 160

# dyld cache mappings (armv7s): parse header for VA->foff
magic = cache[:16]
# header: mapping offset at 0x10 (uint32), mapping count at 0x14
mapoff, mapcount = struct.unpack_from("<II", cache, 0x10)
maps = []
for i in range(mapcount):
    addr, size, foff = struct.unpack_from("<QQQ", cache, mapoff + i*32)  # address,size,fileOffset (mappingInfo: addr,size,foff,maxProt,initProt)
    maps.append((addr, size, foff))
def v2f(v):
    for a, s, f in maps:
        if a <= v < a + s:
            return f + (v - a)
    return None
print("maps:", [(hex(a), hex(s), hex(f)) for a, s, f in maps])

foff = v2f(va)
print(f"VA {va:#x} -> foff {foff:#x}")
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md.detail = False
code = cache[foff:foff + count*4]
n = 0
for ins in md.disasm(code, va):
    tgt = ""
    if ins.mnemonic in ("bl", "blx", "b", "bx") and ins.op_str.startswith("#"):
        t = int(ins.op_str[1:], 16)
        tf = v2f(t)
        tgt = f"   -> {t:#x}"
        if tf is not None:
            # peek first 2 words at target to fingerprint (stub?)
            w0, w1 = struct.unpack_from("<HH", cache, tf)
            tgt += f"  [tf {tf:#x}]"
    print(f"{ins.address:#010x}: {ins.mnemonic:8} {ins.op_str}{tgt}")
    n += 1
    if n >= count:
        break
    # stop at a likely function end (pop pc / bx lr with no more)
