import struct, sys
from doublesix_port_lib import Img, Mapper
S=Img('n69.raw'); T=Img('n61.raw'); M=Mapper(S,T)
base=0xfffffff006e8d940
Q=48
anchors=[]
for k in range(Q):
    v=S.u64(base+8*k)
    if (v>>32)==0xfffffff0 and S.v2f(v) is not None:
        m=M.map_va(v)
        if m: anchors.append((k,m))
print("anchor qwords:", len(anchors), "of", Q, file=sys.stderr)
hits=[]
for s in T.seg:
    if s[4]==0 or not s[0].startswith(("__PLK_DATA","__DATA")): continue
    fo,fs,vm=s[3],s[4],s[1]
    k0,v0=anchors[0]
    for off in range(0, fs-8*Q, 8):
        if struct.unpack_from("<Q",T.b,fo+off+8*k0)[0]!=v0: continue
        if all(struct.unpack_from("<Q",T.b,fo+off+8*k)[0]==val for k,val in anchors):
            hits.append((s[0], vm+off))
print("hits:", [(n,hex(v)) for n,v in hits])
for n,v in hits:
    print("n61 base", hex(v), "count1@+0x28 =", hex(T.u32(v+0x28)), "| n69 count1 =", hex(S.u32(base+0x28)))
