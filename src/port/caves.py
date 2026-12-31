#!/usr/bin/env python3
# Locate the n69 cave region (free padding) and matching free space in n61.
import struct, sys
def segments(b, base=0):
    ncmds = struct.unpack_from("<I", b, base+16)[0]
    off, out = base+32, []
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", b, off)
        if cmd == 0x19:
            name = b[off+8:off+24].rstrip(b"\0").decode()
            vm, vs, fo, fs = struct.unpack_from("<QQQQ", b, off+24)
            out.append((name, vm, vs, fo, fs))
        off += sz
    return out
def seg_of(segs, va):
    for n,vm,vs,fo,fs in segs:
        if fs and vm <= va < vm+fs: return (n,vm,vs,fo,fs)
def v2f(segs, va):
    s = seg_of(segs, va); return (va - s[1] + s[3]) if s else None

S = open(sys.argv[1],"rb").read(); T = open(sys.argv[2],"rb").read()
segS, segT = segments(S), segments(T)
CAVE69 = 0xfffffff0074fb440
print("n69 segments:")
for s in segS: print("  %-16s vm %#012x .. %#012x  fsize %#x" % (s[0], s[1], s[1]+s[4], s[4]))
sc = seg_of(segS, CAVE69)
print("\nn69 cave %#x is in segment %s" % (CAVE69, sc[0]))
# how much zero padding around the n69 caves (stock=unpatched, so should be zeros)
fo = v2f(segS, CAVE69)
# find zero-run containing fo
a=fo
while a>sc[3] and S[a-1]==0: a-=1
e=fo
while e<sc[3]+sc[4] and S[e]==0: e+=1
print("  stock zero-run around cave: va %#x .. %#x (%d bytes free)" % (sc[1]+a-sc[3], sc[1]+e-sc[3], e-a))

# find the same-named segment in n61 and its largest tail zero-run
st = next(s for s in segT if s[0]==sc[0])
print("\nn61 segment %s vm %#012x .. %#012x fsize %#x" % (st[0], st[1], st[1]+st[4], st[4]))
blob = T[st[3]:st[3]+st[4]]
best=(0,0,0); run=0
for i in range(len(blob)):
    if blob[i]==0:
        run+=1
        if run>best[0]: best=(run, i-run+1, i+1)
    else:
        run=0
ra, rb = best[1], best[2]
print("  largest zero-run: va %#x .. %#x (%d bytes free, 16-byte aligned start %#x)" %
      (st[1]+ra, st[1]+rb, best[0], (st[1]+ra+15)&~15))
