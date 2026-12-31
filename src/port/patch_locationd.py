"""patch_locationd.py IN OUT: iOS 6.1.4 locationd opens the modem's USB port itself for hardware type 0x14 (iPhone 5, which N61 is mapped to) instead of
going through CommCenter, which cannot reach this modem. Three bytes: two hardware masks in CLQmiMuxManager's constructor and the client type
CLQmiClientAdapter::create asks for (2 = CommCenter, 1 = own link). Then the page hashes in the ad hoc signature."""
import hashlib, struct, sys
b = bytearray(open(sys.argv[1], "rb").read()); old = bytes(b)
for site, new in (("4df63002c0f20602104235d110f0090f", "4df62002c0f20602104235d110f0190f"), ("1a421cbf022080bd0122", "1a421cbf012080bd0122")):
    site, new = bytes.fromhex(site), bytes.fromhex(new); assert b.count(site) == 1, "not the expected locationd (or already patched)"
    at = b.index(site); b[at:at + len(new)] = new; print("patched at 0x%x" % at)
n, o = struct.unpack_from("<I", b, 16)[0], 28; cs = 0
for _ in range(n):
    c, s = struct.unpack_from("<II", b, o)
    if c == 0x1d: cs = struct.unpack_from("<I", b, o + 8)[0]
    o += s
assert cs and struct.unpack_from(">I", b, cs)[0] == 0xfade0cc0
fixed = 0
for i in range(struct.unpack_from(">I", b, cs + 8)[0]):
    cd = cs + struct.unpack_from(">II", b, cs + 12 + 8 * i)[1]
    if struct.unpack_from(">I", b, cd)[0] != 0xfade0c02: continue
    hoff, _, _, slots, limit = struct.unpack_from(">5I", b, cd + 16); hz, ht, _, pg = b[cd + 36:cd + 40]; H = {1: hashlib.sha1, 2: hashlib.sha256}[ht]
    for data in (old, b):  # the first pass proves the arithmetic on the untouched file
        for p in range(slots):
            h = H(data[p << pg:min((p + 1) << pg, limit)]).digest()[:hz]; q = cd + hoff + p * hz
            if data is old: assert old[q:q + hz] == h, "page %d" % p
            elif b[q:q + hz] != h: b[q:q + hz] = h; fixed += 1
assert fixed and len(b) == len(old)
open(sys.argv[2], "wb").write(b); print("%d page hash(es) updated" % fixed)
