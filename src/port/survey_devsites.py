#!/usr/bin/env python3
# Survey device-specific patch sites: map each n69 VA to n61 and score how much of its
# surrounding code (+-16 words) maps with the same delta. ~1.0 = same code, relocated.
# ~low = the function differs on A8 and needs real reverse engineering.
import re, sys, os
import numpy as np
from doublesix_port_lib import Img, Mapper, NONE

SRC = "Skeuse/tools"
FILES = ["patch_kernelcache_se.py", "patch_kernelcache_p28.py", "patch_kernelcache_p29.py", "patch_kernelcache_p31_touch.py"]
S = Img(sys.argv[1]); T = Img(sys.argv[2]); M = Mapper(S, T)

VA_RE = re.compile(r"0xfffffff0[0-9a-f]{6,}")
LBL_RE = re.compile(r'"([^"]{3,80})"')
rows = []
for fn in FILES:
    lines = open(os.path.join(SRC, fn), encoding="utf-8", errors="replace").read().splitlines()
    for i, line in enumerate(lines):
        if line.lstrip().startswith("#") and "0xfffffff0" not in line: continue
        for m in VA_RE.finditer(line):
            va = int(m.group(0), 16)
            lbl = None
            lm = LBL_RE.findall(line)
            if lm: lbl = lm[-1]
            else:
                for j in range(i-1, max(0, i-4), -1):
                    lm = LBL_RE.findall(lines[j])
                    if lm: lbl = lm[-1]; break
            rows.append((fn.replace("patch_kernelcache_", "").replace(".py", ""), i+1, va, lbl or "?"))

def score(va):
    try:
        wi = S.v2f(va)//4
    except Exception:
        return None, "outside n69"
    if S.v2f(va) is None: return None, "outside n69"
    seg = S.seg_of(va)
    if seg is None: return None, "outside n69"
    if seg[0] not in ("__TEXT_EXEC", "__TEXT", "__DATA_CONST", "__DATA", "__PRELINK_TEXT", "__PLK_TEXT_EXEC", "__KLD"):
        return None, f"seg {seg[0]}"
    # cave check: n69 word is zero => free space, not code
    if S.u32(va) == 0: return None, "cave/zero"
    d0 = int(M.dmap[wi]) if 0 <= wi < len(M.dmap) else NONE
    deltas = []
    for k in range(-16, 17):
        w = wi + k
        if 0 <= w < len(M.dmap):
            d = int(M.dmap[w])
            if d != NONE: deltas.append(d)
    if not deltas: return 0.0, "no map"
    # best constant delta among the window
    import collections
    best, cnt = collections.Counter(deltas).most_common(1)[0]
    # fraction of the window (33 words) that maps with the dominant delta
    frac = cnt / 33.0
    # is the target word exactly the same instruction (masked-equal) at the dominant delta?
    t61 = (wi + best) * 4
    exact = S.mword(va) == T.mword(T.f2v(t61))
    return frac, ("exact" if exact else "shift")

print(f"{'file':9} {'line':>5} {'n69 VA':>14} {'score':>6} {'verdict':8} label")
seen = set()
for fn, ln, va, lbl in rows:
    if va in seen: continue
    seen.add(va)
    sc, verdict = score(va)
    if sc is None:
        print(f"{fn:9} {ln:5} {va:#14x} {'-':>6} {verdict:8} {lbl[:60]}")
    else:
        print(f"{fn:9} {ln:5} {va:#14x} {sc:6.2f} {verdict:8} {lbl[:60]}")
