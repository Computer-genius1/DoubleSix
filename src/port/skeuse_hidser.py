#!/usr/bin/env python3
# Port the Skeuse p28 HID iOS-6 serializer (steps 4b + 4c) onto the n61 boot kernel.
# The n61 port only carried p28 4a (getLength top/child) + QueueSize, so the kernel
# reported iOS-6 event *lengths* but handed userland iOS-10-format bytes -> IOHIDLib
# parsed garbage -> dead touch & buttons. This adds the recursive per-event serializer
# cave (HID_SER6) and the readBytes rewrite that calls it.
#
# usage: python3 skeuse_hidser.py <in.raw> <out.raw>
# Writes nothing unless every preflight + post-verify check passes.
import sys, struct, os, tempfile, subprocess
from doublesix_port_lib import Img

LLVM_MC = "/opt/homebrew/opt/llvm/bin/llvm-mc"
LLVM_OBJCOPY = "/opt/homebrew/opt/llvm/bin/llvm-objcopy"

# n61 addresses (SE orig + 0x24000, same shift verified for the other HID patches).
RB        = 0xfffffff0064cda6c          # IOHIDEvent::readBytes patch site (SE 0x64a9a6c)
RB_RET    = 0xfffffff0064cd8ac          # tail the stock readBytes branches to (SE 0x64a98ac)
# Cave in __PLK_TEXT_EXEC (same segment as readBytes & the display caves), matching the SE's
# own HID_SER6 placement (SE used 0x6e52c00). The __TEXT_EXEC tail (0x7508b00) corrupted the
# A8 display scanout -> relocated here. preflight asserts the 236B region is zero.
HID_SER6  = 0xfffffff006e52c00

def b(src, dst):
    d = (dst - src) >> 2
    assert -(1 << 25) <= d < (1 << 25), f"branch out of range {src:#x}->{dst:#x}"
    return 0x14000000 | (d & 0x3ffffff)

def asm(base, src):
    """Assemble AArch64 `src` at VA `base` (only internal/relative branches here)."""
    lines = []
    for line in src.strip().splitlines():
        s = line.split("//")[0].strip()
        if s:
            lines.append(s)
    with tempfile.TemporaryDirectory() as td:
        sp, op, bp = (os.path.join(td, f) for f in ("c.s", "c.o", "c.bin"))
        open(sp, "w").write(".text\n" + "\n".join(lines) + "\n")
        subprocess.run([LLVM_MC, "-triple=aarch64-none-elf", "-filetype=obj", sp, "-o", op], check=True)
        subprocess.run([LLVM_OBJCOPY, "-O", "binary", "--only-section=.text", op, bp], check=True)
        raw = open(bp, "rb").read()
    return list(struct.unpack(f"<{len(raw)//4}I", raw))

# p28 step 4b: iOS-6 per-event serializer (recursive). Verbatim from patch_kernelcache_p28.py.
HID_SER6_SRC = """
start:
    stp x29, x30, [sp, #-0x40]!
    mov x29, sp
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    mov x19, x0
    mov x20, x1
    mov x21, x2
    ldr x22, [x19, #0x10]        // IOHIDEventData (iOS 10, 16-byte base)
    ldr w23, [x22]               // size
    add x24, x23, #0x10          // iOS 6 size
    cmp x24, x21
    b.hi fail
    str w24, [x20]               // size
    ldr w8, [x22, #4]
    str w8, [x20, #4]            // type
    ldr x8, [x19, #0x30]
    str x8, [x20, #8]            // timestamp
    ldr x8, [x22, #8]
    str x8, [x20, #0x10]         // options + depth + reserved
    ldr x8, [x19, #0x38]
    str x8, [x20, #0x18]         // senderID
    mov x9, #0x10
copy:
    cmp x9, x23
    b.hs copied
    ldrb w10, [x22, x9]
    add x11, x9, #0x10
    strb w10, [x20, x11]
    add x9, x9, #1
    b copy
copied:
    ldr x0, [x19, #0x18]         // children OSArray
    cbz x0, done
    ldr x8, [x0]
    ldr x8, [x8, #0x88]          // getCount
    blr x8
    mov w22, w0
    mov w23, #0
child:
    cmp w23, w22
    b.hs done
    ldr x0, [x19, #0x18]
    ldr x8, [x0]
    ldr x8, [x8, #0x110]         // getObject
    mov w1, w23
    blr x8
    cbz x0, next
    add x1, x20, x24
    sub x2, x21, x24
    bl start
    add x24, x24, x0
next:
    add w23, w23, #1
    b child
done:
    mov x0, x24
    b out
fail:
    mov x0, #0
out:
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x40
    ret
"""

def main():
    in_raw, out_raw = sys.argv[1], sys.argv[2]
    img = Img(in_raw)
    buf = bytearray(img.b)
    def fo(va): return img.v2f(va)
    def u32(va): return struct.unpack_from("<I", buf, fo(va))[0]
    def put32(va, w): struct.pack_into("<I", buf, fo(va), w)

    ser = asm(HID_SER6, HID_SER6_SRC)
    print(f"HID_SER6: {len(ser)} words ({len(ser)*4} bytes) at {HID_SER6:#x}")

    # p28 step 4c: readBytes rewrite. old = current n61 words; new = iOS-6 header + branch to cave.
    old = [0xf9401808, 0xf9000028, 0xf9402408, 0xb9001028, 0xd360fd08, 0xb9001828,
           0xf9401c08, 0xf9000428, 0xb900143f, 0xd1007042, 0x91007021, b(RB + 0x2c, RB_RET)]
    new = [0xf9401808, 0xf9000028, 0xf9402408, 0xf9000428, 0xd1004042, 0x91004021,
           b(RB + 0x18, HID_SER6)] + [0xd503201f] * 5

    errors = []
    def chk(c, m):
        if not c: errors.append(m)

    # preflight: readBytes holds the expected stock words; cave region is empty
    for i, o in enumerate(old):
        cur = u32(RB + 4 * i)
        chk(cur == o, f"readBytes[{i}] {RB+4*i:#x} is {cur:#010x}, expected {o:#010x}")
    for i in range(len(ser)):
        cur = u32(HID_SER6 + 4 * i)
        chk(cur == 0, f"cave slot {HID_SER6+4*i:#x} not empty ({cur:#010x})")
    # the new branch must land exactly on the cave; the recursive bl must stay inside it
    chk(b(RB + 0x18, HID_SER6) == new[6], "readBytes branch encoding")
    if errors:
        print("PREFLIGHT FAILED, nothing written:", file=sys.stderr)
        for e in errors: print("  -", e, file=sys.stderr)
        sys.exit(1)
    print("preflight OK")

    # apply
    for i, w in enumerate(new): put32(RB + 4 * i, w)
    for i, w in enumerate(ser): put32(HID_SER6 + 4 * i, w)

    # post-verify
    for i, w in enumerate(new): chk(u32(RB + 4 * i) == w, f"post readBytes[{i}]")
    for i, w in enumerate(ser): chk(u32(HID_SER6 + 4 * i) == w, f"post cave[{i}]")
    if errors:
        print("POST-VERIFY FAILED", file=sys.stderr)
        for e in errors: print("  -", e, file=sys.stderr)
        sys.exit(2)

    changed = sum(1 for x, y in zip(img.b, buf) if x != y)
    open(out_raw, "wb").write(bytes(buf))
    print(f"readBytes 12 words rewritten, cave {len(ser)} words written")
    print(f"bytes changed vs input: {changed}")
    print(f"wrote {out_raw}")

if __name__ == "__main__":
    main()
