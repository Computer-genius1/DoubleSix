#!/usr/bin/env python3
# Force IOSurface backing physically contiguous on n61 (A8), so the forced iomfb_pa raw-physical
# scanout (getPhysicalAddress of the presented surface) reads a valid contiguous buffer instead of
# garbage. IOSurface::allocate (FUN_0x668c990) builds IOBufferMemoryDescriptor::inTaskWithOptions
# options = 0x110023 (default) / 0x910023 (flag@0x331): both have kIOMemoryPageable (0x20) set and
# lack kIOMemoryPhysicallyContiguous (0x10) -> pageable/scattered pages. We flip the low byte 0x23->0x13
# (clear 0x20 pageable, set 0x10 contiguous; keep 0x3 direction) at the two immediate loads.
# v2: v1 failed EVERY allocation. IOBufferMemoryDescriptor init (0x74ab954) rejects non-pageable memory unless
# inTask == kernel_task, and IOSurface passes NULL. x8 = &page_size (0x75c2060) at that point and kernel_task is at
# 0x75c2050, so load it from [x8, #-0x10]. 0x80 = kIOMemoryHostPhysicallyContiguous: contiguous even with a mapper.
# shortcut: every IOSurface becomes wired + contiguous, restrict to screen-sized ones if big allocations start failing
# usage: python3 iosurf_contig_patch.py <in_main.raw> <out_main.raw>
import sys, struct, hashlib
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

IN, OUT = sys.argv[1], sys.argv[2]
# file offsets in the decompressed kernel (VA 0x668cb44 / 0x668cb50; == file offset for __PLK_TEXT_EXEC)
PATCHES = [
    (0xb68b44, bytes.fromhex("aa8e0011"), bytes.fromhex("aa4e0211")),  # add  w10, w21, #0x23 -> #0x93
    (0xb68b50, bytes.fromhex("69048072"), bytes.fromhex("69128072")),  # movk w9,  #0x23      -> #0x93
    (0xb68ba0, bytes.fromhex("000080d2"), bytes.fromhex("00015ff8")),  # mov  x0, #0           -> ldur x0, [x8, #-0x10]
]
orig = open(IN, "rb").read()
buf = bytearray(orig)

# preflight: exact original bytes must be present
for off, old, new in PATCHES:
    cur = bytes(buf[off:off+4])
    assert cur == old, f"PREFLIGHT FAILED @ {off:#x}: {cur.hex()} != expected {old.hex()}"
# apply
for off, old, new in PATCHES:
    buf[off:off+4] = new
# verify bytes
for off, old, new in PATCHES:
    assert bytes(buf[off:off+4]) == new, f"post-write mismatch @ {off:#x}"
# self-check: only bytes within the two patched instruction words changed, size unchanged
diff = [i for i in range(len(orig)) if orig[i] != buf[i]]
allowed = set(range(0xb68b44, 0xb68b48)) | set(range(0xb68b50, 0xb68b54)) | set(range(0xb68ba0, 0xb68ba4))
assert diff and set(diff) <= allowed, f"unexpected changed bytes: {[hex(d) for d in diff[:12]]}"
assert len(buf) == len(orig), "size changed!"
# decode-check: confirm the patched instructions are the intended ones
md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
want = {0xb68b44: ("add",  "w10, w21, #0x93"), 0xb68b50: ("movk", "w9, #0x93"),
        0xb68ba0: ("ldur", "x0, [x8, #-0x10]")}
for off, (mn, ops) in want.items():
    ins = next(md.disasm(bytes(buf[off:off+4]), 0xfffffff000000000 | off))
    got = (ins.mnemonic, ins.op_str)
    assert got == (mn, ops), f"decode @ {off:#x}: got {got}, want {(mn, ops)}"
    print(f"  {off:#x}: {ins.mnemonic} {ins.op_str}  OK")
open(OUT, "wb").write(bytes(buf))
print(f"wrote {OUT}: IOSurface backing -> physically contiguous (12 bytes)  sha256 {hashlib.sha256(bytes(buf)).hexdigest()}")
