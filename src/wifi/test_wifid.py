#!/usr/bin/env python3
# DoubleSix. GPL-2.0-or-later, see LICENSE.
"""Runs the finished tweak inside Apple's own wifid of iOS 6.1.4, in an emulator: python3 src/wifi/test_wifid.py WIFID WiFiFix.dylib  (needs unicorn and llvm-objdump)
The tweak finds its way into the program by itself; then the program reads the beacons of made-up networks and asks the Wi-Fi driver to join. Every answer has to be the one DoubleSix's own patch gives."""
import contextlib, io, os, struct, subprocess, sys
D = os.path.dirname(os.path.abspath(__file__)); T = D + "/../../tools/test_wifi.py"; wifid, dylib = sys.argv[1:3]
sys.argv = [T, wifid]; g = {"__file__": T, "__name__": "x"}
with contextlib.redirect_stdout(io.StringIO()): exec(compile(open(T).read(), T, "exec"), g)
Wifid, CALLS, rsn, stock, new = (g[k] for k in ("Wifid", "CALLS", "rsn", "stock", "new"))
from unicorn import *
from unicorn.arm_const import *
SET, ADD, BASE, FN = 0x85b44, 0x85b10, 0x50000000, 0x32000000      # wifid's two stubs; where the tweak and the system's functions are put
b = open(dylib, "rb").read()
def table(what): return [l.split() for l in subprocess.run(["llvm-objdump", "--macho", what, dylib], capture_output=True, text=True, check=True).stdout.splitlines() if " 0x" in l]
binds = [(int(p[2], 16), p[-1]) for w in ("--bind", "--lazy-bind") for p in table(w)]; rebases = [int(p[2], 16) for p in table("--rebase")]; assert binds and rebases
NAMES = sorted({n for _, n in binds})


class Tweaked(Wifid):
    used = 0
    def __init__(s, name=b"/usr/sbin/wifid"):
        super().__init__(stock); u = s.u; u.mem_map(BASE, 0x20000); u.mem_map(FN, 0x1000); u.mem_write(FN, b"\x1e\xff\x2f\xe1" * 1024); u.mem_map(0x33000000, 0x1000); n, q = struct.unpack_from("<I", b, 16)[0], 28; init = None
        for _ in range(n):
            c, z = struct.unpack_from("<II", b, q)
            if c == 1:
                va, vs, fo, fs = struct.unpack_from("<4I", b, q + 24); u.mem_write(BASE + va, b[fo:fo + fs])
                for k in range(struct.unpack_from("<I", b, q + 48)[0]):
                    if b[q + 56 + 68 * k:].startswith(b"__mod_init_func"): init = struct.unpack_from("<I", b, q + 88 + 68 * k)[0]
            q += z
        word = lambda a: struct.unpack("<I", u.mem_read(a, 4))[0]; put = lambda a, v: u.mem_write(a, struct.pack("<I", v))
        for a in rebases: put(BASE + a, word(BASE + a) + BASE)
        for a, f in binds: put(BASE + a, FN + 16 * NAMES.index(f))
        put(FN + 16 * NAMES.index("_kCFBooleanFalse"), s.false); u.mem_write(0x33000000, name + b"\0")
        u.hook_add(UC_HOOK_CODE, s.system, begin=FN, end=FN + 0xfff); s.before = word(0x86124), word(0x860f0)
        s.call(word(BASE + init)); s.on = (word(0x86124), word(0x860f0)) != s.before
    def text(s, p): r = bytes(s.u.mem_read(p, 200)); return r[:r.index(0)]
    def stub(s, u, pc, size, x):
        if pc in (SET, ADD): return   # the program's real stubs: on to the tweak
        super().stub(u, pc, size, x)
    def system(s, u, pc, size, _):
        a = [u.reg_read(r) for r in g["R"]]; O = s.obj; f = NAMES[(pc - FN) // 16][1:]; r = 0; s.used += 1
        if f in ("CFDictionarySetValue", "CFDictionaryAddValue"): k = s.key(a[1]); O[a[0]].__setitem__(k, a[2]) if f[12] == "S" or k not in O[a[0]] else None
        elif f == "CFDictionaryGetValue": r = O[a[0]].get(s.key(a[1]), 0)
        elif f == "CFDictionaryCreateMutableCopy": r = s.new(dict(O[a[2]]))
        elif f == "CFArrayCreateMutable": r = s.new([])
        elif f == "CFArrayAppendValue": O[a[0]].append(a[1])
        elif f == "CFArrayGetCount": r = len(O[a[0]])
        elif f == "CFArrayGetValueAtIndex": r = O[a[0]][a[1]]
        elif f == "CFNumberGetValue": assert a[1] == 9; u.mem_write(a[2], struct.pack("<I", O[a[0]])); r = 1
        elif f == "CFGetTypeID": r = {dict: 1, list: 2, int: 3, bool: 4, bytes: 5}[type(O[a[0]])]
        elif f in ("CFDictionaryGetTypeID", "CFArrayGetTypeID", "CFNumberGetTypeID"): r = {"D": 1, "A": 2, "N": 3}[f[2]]
        elif f == "CFEqual": r = int(s.key(a[0]) == s.key(a[1]))
        elif f == "_dyld_get_image_header": r = 0x1000
        elif f == "_dyld_get_image_name": r = 0x33000000
        elif f == "strrchr": t = s.text(a[0]).rfind(bytes([a[1]])); r = a[0] + t if t >= 0 else 0
        elif f == "strcmp": r = int(s.text(a[0]) != s.text(a[1]))
        elif f == "strncmp": r = int(s.text(a[0])[:a[2]] != s.text(a[1])[:a[2]])
        elif f == "open": assert s.text(a[0]) == b"/var/run/wififix.pid"; r = 3
        elif f == "write": r = a[2]
        elif f == "snprintf": r = 2
        elif f == "getpid": r = 42
        else: assert f in ("CFRelease", "close", "_dyld_get_image_vmaddr_slide"), f
        u.reg_write(UC_ARM_REG_R0, r)   # and the "bx lr" there goes back
    def call(s, f, *a):
        if f == 0x4e7d0 and s.ft is not None:       # as wifid does just before it joins: note whether this phone does 802.11r, through the same stub
            s.arm(SET, a[1], FT, s.true if s.ft else s.false)
        return super().call(f, *a)
    def arm(s, f, *a):
        for r, v in zip(g["R"], a): s.u.reg_write(r, v)
        s.u.reg_write(UC_ARM_REG_SP, 0x100f0000); s.u.reg_write(UC_ARM_REG_LR, 0x30000000); s.u.emu_start(f, 0x30000000, count=200000)
    ft = None


# wifid's own constant "FT_ENABLED"
at = stock.index(b"\0FT_ENABLED\0") + 1 + 0x1000; FT = next(0x885f8 + k for k in range(0, 0xb8e0, 16) if struct.unpack_from("<I", stock, 0x885f8 - 0x1000 + k + 8)[0] == at)
assert not Tweaked(b"/usr/sbin/other").on, "it changed another program"
n = fixed = joined = 0
for akms in ([2], [2, 8], [8, 2], [2, 6, 8], [2, 4], [2, 4, 8, 9], [8, 9, 2, 4], [2, 8, 24], [1], [1, 5], [1, 3], [1, 3, 5], [8], [8, 9], [6], [18]):
    for caps in (0, 0x80, 0xc0):
        for ft in (True, False):
            ie = rsn(akms, caps); t = Tweaked(); assert t.on; t.ft = ft; was = t.used; a, _ = t.join(ie, None); assert t.used > was
            want, _ = Wifid(new).join(ie, ft); old, _ = Wifid(stock).join(ie, ft); same = lambda v: "refused" if isinstance(v, int) else v   # which error is no matter
            assert same(a) == same(want), (akms, caps, ft, a, want, old); n += 1; fixed += same(old) != same(a); joined += same(a) != "refused"
print("the tweak in Apple's wifid: %d networks, each as with DoubleSix's patch; %d joined; %d go otherwise than with iOS 6 alone" % (n, joined, fixed))
