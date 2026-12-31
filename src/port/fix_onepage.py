#!/usr/bin/env python3
"""fix_onepage.py <in-root> <out-root>: armv7s dylibs/bundles whose whole image fits one 16K page die in dyld on n61 (SIGBUS on the first
__LINKEDIT read, see PORT_RESULTS). Move __LINKEDIT to its own 16K page (vmaddr = fileoff = 0x4000), the layout AppleAwatchd-plugin has
and loads with, then re-sign ad hoc. Skips anything whose layout it does not fully understand."""
import os, struct, subprocess, sys
PG = 0x4000
OFFS = {0x22: (8, 16, 24, 32, 40), 0x80000022: (8, 16, 24, 32, 40), 2: (8, 16), 0xB: (32, 40, 48, 56, 64, 72),  # DYLD_INFO, SYMTAB, DYSYMTAB
        0x1D: (8,), 0x1E: (8,), 0x26: (8,), 0x29: (8,), 0x2B: (8,)}  # signature, split info, function starts, data in code, DRs
PLAIN = {1, 0xD, 0xC, 0x80000018, 0x8000001F, 0x1B, 0x25, 0x2A, 0x2D}  # segment, ids, dylibs, uuid, min version, source version

def cmds(d):
    n, = struct.unpack_from("<I", d, 16); o = 28
    for _ in range(n):
        c, z = struct.unpack_from("<II", d, o); yield o, c; o += z

def move(d):
    """returns the moved image, or None if it is not a one-page image"""
    if d[:4] != b"\xce\xfa\xed\xfe" or struct.unpack_from("<I", d, 12)[0] == 2: return None
    le = [o for o, c in cmds(d) if c == 1 and d[o + 8:o + 24].rstrip(b"\0") == b"__LINKEDIT"]
    if not le: return None
    va, _, fo, fs = struct.unpack_from("<4I", d, le[0] + 24)
    if va >= PG: return None
    assert va == fo and fo + fs == len(d), "unexpected __LINKEDIT layout"
    out = bytearray(d); delta = PG - fo
    for o, c in cmds(d):
        assert c in OFFS or c in PLAIN, f"unknown load command {c:#x}"
        for k in OFFS.get(c, ()):
            v, = struct.unpack_from("<I", d, o + k)
            if v:
                assert fo <= v <= len(d), f"offset {v:#x} outside __LINKEDIT"
                struct.pack_into("<I", out, o + k, v + delta)
    struct.pack_into("<I", out, le[0] + 24, PG); struct.pack_into("<I", out, le[0] + 32, PG)
    return out[:fo] + bytes(delta) + out[fo:]

def tables(d):
    """everything dyld reads through the offsets above, for the before/after check"""
    r = []
    for o, c in cmds(d):
        if c in (0x22, 0x80000022):
            for k in OFFS[c]: a, n = struct.unpack_from("<II", d, o + k); r.append(bytes(d[a:a + n]))
        elif c == 2: a, n, s, m = struct.unpack_from("<4I", d, o + 8); r += [bytes(d[a:a + 12 * n]), bytes(d[s:s + m]).rstrip(b"\0")]
        elif c == 0xB: a, n = struct.unpack_from("<II", d, o + 56); r.append(bytes(d[a:a + 4 * n]))
    return r

if __name__ == "__main__":
    src, dst = map(os.path.abspath, sys.argv[1:3]); done = 0
    for r, _, fs in os.walk(src):
        for f in fs:
            p = os.path.join(r, f)
            if os.path.islink(p): continue
            d = open(p, "rb").read()
            try: m = move(d)
            except AssertionError as e: print("SKIP", os.path.relpath(p, src), e); continue
            if m is None: continue
            q = os.path.join(dst, os.path.relpath(p, src)); os.makedirs(os.path.dirname(q), exist_ok=True)
            open(q, "wb").write(m); os.chmod(q, 0o755)
            subprocess.run(["codesign", "-f", "-s", "-", "--preserve-metadata=identifier,entitlements", q], check=True, capture_output=True)
            n = open(q, "rb").read()
            assert tables(n) == tables(d) and move(n) is None, f"check failed: {q}"
            done += 1
    print(done, "images moved")
