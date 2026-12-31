#!/usr/bin/env python3
"""Builds the A8 (n61) graphics stack from Apple's 14D27 armv7s cache with the 6S tools, AGXMetalA8 in place of AGXMetalA9.
usage: cd gpu; python3 -B build_stack.py <Skeuse/tools>     (work/mnt_ios10 -> mounted iOS 10.2.1 root; output in deploy/se_hardware)"""
import os, shutil, sys
sys.path.insert(0, sys.argv.pop(1))
import extract_gles10 as X, rebuild_gpu_dyld_info as B, link_se_gpu_compat as L, link_se_mtlc as M, compact_gpu_dylib as C
B.TARGETS = [(a.replace("AGXMetalA9", "AGXMetalA8"), b.replace("AGXMetalA9", "AGXMetalA8")) for a, b in B.TARGETS]
ALL = B.TARGETS + B.GLES10_TARGETS
shutil.rmtree("deploy/se_hardware/System", ignore_errors=True)
X.GLES10_TARGETS = ALL
os.makedirs("deploy/se_hardware/System/Library/Frameworks/Metal.framework")
X.main()
for _, p in ALL: L.patch_binary(p)
B.main()
sys.argv.append("--gles10"); B.main()
M.main(next(p for _, p in ALL if p.endswith("/Metal")))
os.makedirs("work/pre", exist_ok=True)            # verify_stack.py compares against these
for _, p in ALL: shutil.copy2(p, "work/pre/"); C.compact_dylib(p)

# The A8's kernel entry names Apple's older GL driver (AGXGLDriver), which this stack does not have; the A9's names the Metal renderer.
# libGFXShar10 compares the name with "AppleMetalGLRenderer" (still in r1): take that string instead of comparing.
p = "deploy/se_hardware/System/Library/Frameworks/OpenGLE1.framework/libGFXShar10.dylib"; b = bytearray(open(p, "rb").read())
assert b[0x1640:0x1646] == bytes.fromhex("05f06aed10b3"), b[0x1640:0x1646].hex()      # blx strcmp; cbz r0, <build the path from r4>
b[0x1640:0x1644] = bytes.fromhex("0c460020"); open(p, "wb").write(b)                   # mov r4, r1; movs r0, #0
os.system(f"codesign -f -s - {p}")
assert not os.system("python3 patch_rgb.py deploy/se_hardware/System/Library/Extensions/AppleMetalGLRenderer.bundle/AppleMetalGLRenderer")
