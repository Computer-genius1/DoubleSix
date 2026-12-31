#!/usr/bin/env python3
"""Checks build_stack.py's output. (1) Every `add rX, pc` that reached a moved segment before compaction reaches the same byte after it.
(2) Every imported symbol exists in the library it names (iOS 6 cache, the new stack, libSkeuSECompat).
usage: cd gpu; python3 -B verify_stack.py <Skeuse/tools> <iOS 6 armv7s cache>"""
import glob, os, re, struct, subprocess, sys
sys.path.insert(0, sys.argv[1])
import compact_gpu_dylib as C
R = "deploy/se_hardware"
new = [p for p in glob.glob(R + "/**/*", recursive=True) if os.path.isfile(p) and open(p, "rb").read(4) == b"\xce\xfa\xed\xfe" and "Compat" not in p]
def segs(b):
    o, out, secs = 28, [], {}
    for _ in range(struct.unpack_from("<I", b, 16)[0]):
        c, z = struct.unpack_from("<II", b, o)
        if c == 1:
            vm, vsz, fo, fsz, _, _, n = struct.unpack_from("<7I", b, o + 24); out.append((vm, vsz, fo))
            for k in range(n):
                q = o + 56 + 68 * k; secs[b[q:q+16].split(b"\0")[0], len(out) - 1] = struct.unpack_from("<3I", b, q + 32)
        o += z
    return out, secs
def refs(b):
    """(address of add, target) for every add rX, pc whose rX was built by movw/movt or a pc-relative literal, any distance back"""
    sg, sc = segs(b); a, n, f = sc[b"__text", 0]; val, res, unk, p = {}, {}, [], 0
    while p + 2 <= n:
        h = struct.unpack_from("<H", b, f + p)[0]
        if C.is_thumb32(h):
            h2 = struct.unpack_from("<H", b, f + p + 2)[0]
            if C.is_movw(h, h2): r, i = C.decode_movw_movt(h, h2); val[r] = i
            elif C.is_movt(h, h2):
                r, i = C.decode_movw_movt(h, h2)
                if r in val: val[r] = (val[r] & 0xffff) | i << 16
            elif (h & 0xff7f) == 0xf85f:
                q = ((a + p + 4) & ~3) + ((h2 & 0xfff) if h & 0x80 else -(h2 & 0xfff)); val[h2 >> 12] = struct.unpack_from("<I", b, f + q - a)[0]
            p += 4; continue
        if (h & 0xf800) == 0x4800: val[(h >> 8) & 7] = struct.unpack_from("<I", b, f + (((a + p + 4) & ~3) + (h & 0xff) * 4) - a)[0]
        elif (h & 0xff78) == 0x4478:
            r = ((h >> 4) & 8) | (h & 7)
            if r in val: res[p] = (a + p + 4 + val.pop(r)) & 0xffffffff
            else: unk.append(p)
        p += 2
    return res, unk
bad = 0
for p in new:
    o, n = open("work/pre/" + os.path.basename(p), "rb").read(), open(p, "rb").read()
    so, sn = segs(o)[0], segs(n)[0]; ro, uo = refs(o); rn, un = refs(n); miss = out = 0
    for k, t in ro.items():
        i = next((i for i, (v, z, _) in enumerate(so) if v <= t < v + z), None)
        if i is None: out += 1; continue
        if rn.get(k) != t - so[i][0] + sn[i][0]: miss += 1; print("  MISSED", os.path.basename(p), hex(so[0][0] + k), hex(t))
    bad += miss
    print(f"{os.path.basename(p):28s} pc-refs {len(ro):5d} missed {miss} outside-image {out} unknown {len(uo)}")
cache = open(sys.argv[2], "rb").read()
mo, mc, io, ic = struct.unpack_from("<4I", cache, 0x10)
maps = [struct.unpack_from("<QQQ", cache, mo + 32 * i) for i in range(mc)]
fo = lambda v: next((v - a + f for a, s, f in maps if a <= v < a + s), None)
imgs = {}
for i in range(ic):
    a, _, _, po = struct.unpack_from("<QQQI", cache, io + 32 * i); imgs[cache[po:cache.index(b"\0", po)].decode()] = fo(a)
def exports(b, base, seen=()):
    out, o = set(), base + 28
    for _ in range(struct.unpack_from("<I", b, base + 16)[0]):
        c, z = struct.unpack_from("<II", b, o)
        if c in (0x22, 0x80000022):
            e, n = struct.unpack_from("<2I", b, o + 40); t = b[e:e + n]
            def walk(q, pre):
                sz, q = C.read_uleb(t, q)
                if sz: out.add(pre)
                q += sz; k = t[q]; q += 1
                for _ in range(k):
                    x = t.index(0, q); c2, q2 = C.read_uleb(t, x + 1); walk(c2, pre + t[q:x]); q = q2
            if n: walk(0, b"")
        elif c == 0x8000001f:      # re-exported library
            d = b[o + struct.unpack_from("<I", b, o + 8)[0]:o + z].split(b"\0")[0].decode()
            if d in imgs and d not in seen: out |= exports(cache, imgs[d], (*seen, d))
        o += z
    return out
memo = {}
def lib(path):
    if path not in memo:
        d = R + path
        memo[path] = exports(open(d, "rb").read(), 0) if os.path.isfile(d) else exports(cache, imgs[path], (path,)) if path in imgs else None
    return memo[path]
for p in new:
    txt = subprocess.run(["otool", "-L", p], capture_output=True, text=True).stdout
    deps = re.findall(r"^\t(\S+) \(", txt, re.M); own = deps[0]
    for d in deps[1:]:
        if lib(d) is None: print("  NO LIBRARY", os.path.basename(p), d)
    b = open(p, "rb").read(); o = 28; ords = []
    for _ in range(struct.unpack_from("<I", b, 16)[0]):
        c, z = struct.unpack_from("<II", b, o)
        if c in (0xc, 0x18, 0x80000018, 0x8000001f): ords.append((b[o + struct.unpack_from("<I", b, o + 8)[0]:o + z].split(b"\0")[0].decode(), c))
        if c == 0x80000022 or c == 0x22: bo, bn = struct.unpack_from("<2I", b, o + 16)
        o += z
    s, q, cur, weak = b[bo:bo + bn], 0, 0, False
    while q < len(s):
        x = s[q]; q += 1; op, im = x & 0xf0, x & 15
        if op == 0x10: cur = im
        elif op == 0x20: cur, q = C.read_uleb(s, q)
        elif op == 0x30: cur = -1 if im else 0
        elif op == 0x40:
            e = s.index(0, q); sym = s[q:e]; q = e + 1; weak = im & 1
            if cur > 0:
                l = lib(ords[cur - 1][0])
                if l is None or sym not in l:
                    print("  UNRESOLVED", "(weak)" if weak or ords[cur - 1][1] == 0x80000018 else "", os.path.basename(p), sym.decode(), "from", ords[cur - 1][0]); bad += not weak
        elif op in (0x60,): _, q = C.read_uleb(s, q)
        elif op in (0x70, 0x80, 0xa0): _, q = C.read_uleb(s, q)
        elif op == 0xc0: _, q = C.read_uleb(s, q); _, q = C.read_uleb(s, q)
sys.exit(f"{bad} problems" if bad else 0)
