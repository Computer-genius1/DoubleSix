#!/usr/bin/env python3
"""
commit_persist_patch.py  -  n61 (A8) display swap-commit persistence fix.

Root cause (static RE, see session notes 2606505f):
  The per-VBI swap driver FUN_693e7a4 (AppleH7DisplayPipe vtbl+0x820) only takes
  the swap-COMMIT path -- which persists the presented surface into the pipe's
  "currently displayed" slot [pipe+0x758] via vtbl+0x818(commit) -- when the
  takeover flag [pipe+0xb52]==0. But the iomfb_pa takeover FUN_e2680c (forced on
  for n61 because disp0's DART is unmapped) sets [0xb52]=1, and it is only cleared
  by the plane-0 release path, which normal flips never hit. So CA's frames are
  programmed to scanout transiently (slow path) but never persisted; when CA idles
  the plane sees a null surface and is disabled -> black.

  The [0xcae] (iomfb_display_drop_noop_swap) gate ahead of it DEFAULTS to 1
  (verified: start() sets 1 then only overrides if the boot-arg is present), so
  the commit gate is reached. NOP'ing the one branch that skips on [0xb52]!=0
  lets ready swaps commit+persist regardless of takeover state. Only ready swaps
  ([swap+0x148]==[swap+0x14c]) commit; the retire cleanly releases the (null) old
  [0x758], so no premature teardown or leak.

Patch: one instruction.
  VA 0xfffffff00693e7c4  file-off 0xe1a7c4
    cbnz w8, #0xfffffff00693e848   (28 04 00 35)  ->  nop (1f 20 03 d5)

shortcut: assumes [0xcae]!=override and [0x758] contiguity fix already present;
          if a future build passes iomfb_display_drop_noop_swap=0 this is a no-op
          and the [0xcae] cbz at 0xe1a7bc would also need NOP'ing.

Usage: python3 commit_persist_patch.py <in_payload.raw> <out_payload.raw>
"""
import sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

FO_CBNZ      = 0xe1a7c4          # VA 0xfffffff00693e7c4
ORIG_CBNZ    = bytes.fromhex("28040035")   # cbnz w8, #...e848
NOP          = bytes.fromhex("1f2003d5")    # nop
FO_CONTIG    = 0xb68b45          # IOSurface contiguity patch marker byte (0x4e)
FO_CAE_CBZ   = 0xe1a7bc          # [0xcae] gate (must still be a cbz, sanity)
ORIG_CAE_CBZ = bytes.fromhex("68040034")   # cbz w8, #...e848

def main():
    if len(sys.argv) != 3:
        sys.exit("usage: commit_persist_patch.py <in.raw> <out.raw>")
    data = bytearray(open(sys.argv[1], "rb").read())

    # --- preflight ---
    got = bytes(data[FO_CBNZ:FO_CBNZ+4])
    assert got == ORIG_CBNZ, f"cbnz site: expected {ORIG_CBNZ.hex()} got {got.hex()} @ {FO_CBNZ:#x}"
    got_cae = bytes(data[FO_CAE_CBZ:FO_CAE_CBZ+4])
    assert got_cae == ORIG_CAE_CBZ, f"cae gate changed? expected {ORIG_CAE_CBZ.hex()} got {got_cae.hex()}"
    assert data[FO_CONTIG] == 0x4e, (
        f"contiguity patch NOT present (byte@{FO_CONTIG:#x}={data[FO_CONTIG]:#x}, want 0x4e) "
        "-- patch the already-contiguity-patched kernel, not a stock one")

    before = bytes(data)
    # --- apply ---
    data[FO_CBNZ:FO_CBNZ+4] = NOP

    # --- verify ---
    diff = [i for i in range(len(before)) if before[i] != data[i]]
    assert diff and all(FO_CBNZ <= i < FO_CBNZ+4 for i in diff), f"unexpected diff set: {[hex(d) for d in diff]}"
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    ins = next(md.disasm(bytes(data[FO_CBNZ:FO_CBNZ+4]), 0xfffffff00693e7c4))
    assert ins.mnemonic == "nop", f"patched word is {ins.mnemonic}, not nop"

    open(sys.argv[2], "wb").write(data)
    print(f"OK: NOP'd cbnz @ {FO_CBNZ:#x} (VA 0x93e7c4); {len(diff)} byte(s) changed; contiguity patch intact.")

if __name__ == "__main__":
    main()
