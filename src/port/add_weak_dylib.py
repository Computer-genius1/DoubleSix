#!/usr/bin/env python3
"""add_weak_dylib.py <in> <out> <dylib path>: append one LC_LOAD_WEAK_DYLIB to a thin armv7s executable and re-sign it ad hoc (entitlements kept).
Weak: if the dylib is ever missing or unloadable, the app starts without it."""
import struct, subprocess, sys
src, dst, path = sys.argv[1:4]; d = bytearray(open(src, "rb").read())
assert d[:4] == b"\xce\xfa\xed\xfe", "not a thin 32-bit Mach-O"
n, z = struct.unpack_from("<II", d, 16); end = 28 + z; o = 28; first = len(d)
assert path.encode() not in d[28:end], "already added"
for _ in range(n):
    c, s = struct.unpack_from("<II", d, o)
    if c == 1:
        for k in range(struct.unpack_from("<I", d, o + 48)[0]):
            f, = struct.unpack_from("<I", d, o + 56 + k * 68 + 40)
            if f: first = min(first, f)
    o += s
name = path.encode() + b"\0"; name += bytes(-len(name) % 4)
cmd = struct.pack("<6I", 0x80000018, 24 + len(name), 24, 2, 0x10000, 0x10000) + name
assert end + len(cmd) <= first and not any(d[end:end + len(cmd)]), "no room for the load command"
d[end:end + len(cmd)] = cmd; struct.pack_into("<II", d, 16, n + 1, z + len(cmd)); open(dst, "wb").write(d)
subprocess.run(["codesign", "-f", "-s", "-", "--digest-algorithm=sha1", "--preserve-metadata=identifier,entitlements,requirements", dst], check=True)
e = open(dst, "rb").read(); assert e[end:end + len(cmd)] == cmd and e[first:first + 0x1000] == d[first:first + 0x1000], "check failed"
