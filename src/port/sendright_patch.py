#!/usr/bin/env python3
# iosurf_sendright (p28 default group) ported to n61: IOSurfaceSendRight::sMethods[0].count1
# outputStructSize 0x3c8 -> 0xffffffff, so iOS 6 _IOSurfaceClientLookupFromMachPort (surface lookup from a
# mach send-right, used by the compositor) is no longer rejected for size mismatch on the iOS 10 kernel.
# Table located on n61 by func-pointer map (0x64d9684->0x6696684, unique) AND layout-adjacency to the Root table.
# usage: python3 sendright_patch.py <in.raw> <out.raw>
import sys, struct, hashlib
from doublesix_port_lib import segments
TBL = 0xfffffff006ef68c0            # IOSurfaceSendRight sMethods[0] base on n61
OFF = 0x28                          # count1 (outputStructSize) within the entry
VA  = TBL + OFF                     # 0xfffffff006ef68e8
def v2f(segs, va):
    for nm,vm,vs,fo,fs in segs:
        if vm <= va < vm+vs: return fo+(va-vm)
    raise RuntimeError("va not mapped")
buf = bytearray(open(sys.argv[1],"rb").read()); OUT = sys.argv[2]
segs = segments(buf)
fo = v2f(segs, VA)
# preflight: confirm the whole entry still matches (object=0, func in TEXT, count0=2, count1=0x3c8)
base_fo = v2f(segs, TBL)
obj = struct.unpack_from("<Q", buf, base_fo)[0]
func= struct.unpack_from("<Q", buf, base_fo+0x08)[0]
c0  = struct.unpack_from("<Q", buf, base_fo+0x18)[0]
c1  = struct.unpack_from("<I", buf, fo)[0]
assert obj==0 and 0xfffffff006000000<=func<0xfffffff008000000 and c0==2 and c1==0x3c8, \
    f"preflight mismatch: obj={obj:#x} func={func:#x} c0={c0:#x} c1={c1:#x}"
struct.pack_into("<I", buf, fo, 0xffffffff)
assert struct.unpack_from("<I", buf, fo)[0]==0xffffffff
open(OUT,"wb").write(bytes(buf))
print("wrote %s  (count1 @ %#x: 0x3c8 -> 0xffffffff)  sha256 %s"
      % (OUT, VA, hashlib.sha256(bytes(buf)).hexdigest()[:16]))
