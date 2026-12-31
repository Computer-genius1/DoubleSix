#!/usr/bin/env python3
"""seatbelt_patch.py <in_main.raw> <out_main.raw>: port of the 6S's p28 step 7 (Sandbox mpo_cred_label_update_execve gets 0
seatbelt profiles) to n61. Without it iOS 10 rejects iOS 6's sandbox profiles and SIGKILLs Mail and others at launch."""
import sys
FO, OLD, NEW = 0x107d6c0, bytes.fromhex("1a170094"), bytes.fromhex("000080d2")   # bl amfi_copy_seatbelt_profiles -> mov x0, #0
CTX = bytes.fromhex("e00314aa")                                                  # the mov x0, x20 before it
d = bytearray(open(sys.argv[1], "rb").read())
assert d[FO - 4:FO] == CTX and d[FO:FO + 4] == OLD, f"unexpected bytes {d[FO - 4:FO + 4].hex()}"
d[FO:FO + 4] = NEW
open(sys.argv[2], "wb").write(d)
print(f"patched {FO:#x}")
