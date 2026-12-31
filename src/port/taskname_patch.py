#!/usr/bin/env python3
"""taskname_patch.py IN OUT (raw n61 kernel). iOS 10's task_name_for_pid refuses a process whose effective user differs from the caller's. iOS 6's backboardd (user mobile) kills any app
whose task name port it cannot get, so setuid-root apps (iFile, PowerApp) died at launch. Drops only that check: the real user must still match, and a name port gives no control of the task."""
import struct, sys
sys.dont_write_bytecode = True
from doublesix_port_lib import Img
src, dst = sys.argv[1:]; T = Img(src); k = bytearray(T.b); o = T.v2f(0xfffffff00741cb90)
assert struct.unpack_from("<2I", k, o) == (0x6b0802ff, 0x54000961), "unexpected code"      # cmp w23, w8 (effective uids); b.ne deny
assert struct.unpack_from("<2I", k, o + 0x2c) == (0x6b0802df, 0x54000801), "unexpected code"  # cmp w22, w8 (real uids); b.ne deny: kept
struct.pack_into("<I", k, o + 4, 0xd503201f); open(dst, "wb").write(k); print("1 instruction at 0xfffffff00741cb94")
