#!/usr/bin/env python3
# Port Skeuse code caves from n69 (A9) to n61 (A8): place in n61 free space,
# keep intra-cave branches, remap branch-backs into the hooked function, re-encode the hook.
import struct, collections, sys
import numpy as np
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
MD = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

def segments(b, base=0):
    ncmds = struct.unpack_from("<I", b, base+16)[0]; off, out = base+32, []
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", b, off)
        if cmd == 0x19:
            name=b[off+8:off+24].rstrip(b"\0").decode(); vm,vs,fo,fs=struct.unpack_from("<QQQQ",b,off+24); out.append((name,vm,vs,fo,fs))
        off += sz
    return out
def masked(b):
    w=np.frombuffer(b[:len(b)//4*4],dtype="<u4").astype(np.uint32); m=w.copy()
    sel=(w&0x7c000000)==0x14000000; m[sel]=w[sel]&0xfc000000
    sel=np.isin(w&0x9f000000,[0x90000000,0x10000000]); m[sel]=w[sel]&0x9f00001f
    sel=((w&0xff000010)==0x54000000)|((w&0x7e000000)==0x34000000)|((w&0x3b000000)==0x18000000); m[sel]=w[sel]&0xff00001f
    sel=(w&0x7e000000)==0x36000000; m[sel]=w[sel]&0xfff8001f
    sel=((w&0xff800000)==0x91000000)|((w&0xbfc00000)==0xb9400000)|((w&0xffc00000)==0xf9400000)|((w&0xffc00000)==0xf9000000)|((w&0xbfc00000)==0xb9000000); m[sel]=w[sel]&0xffc003ff
    hi=np.zeros_like(w,dtype=bool); hi[1:]=w[1:]==0xfffffff0; lo=np.zeros_like(hi); lo[:-1]=hi[1:]; m[lo]=0
    return w,m
K=6
def keys(m):
    m64=m.astype(np.uint64); k=np.zeros(len(m)-K+1,dtype=np.uint64)
    for j in range(K): k=k*np.uint64(0x100000001b3)^m64[j:len(m)-K+1+j]
    nz=np.zeros(len(k),dtype=np.int32)
    for j in range(K): nz+=(m[j:len(m)-K+1+j]!=0)
    k[nz<4]=0; return k
NONE=np.iinfo(np.int64).min
def build_map(ms,mt):
    ks,kt=keys(ms),keys(mt); order=np.argsort(kt,kind="stable"); kts=kt[order]
    uk,first,cnt=np.unique(kts,return_index=True,return_counts=True)
    idx=np.searchsorted(uk,ks); idx[idx>=len(uk)]=0
    hit=(uk[idx]==ks)&(cnt[idx]==1)&(ks!=0); tpos=np.full(len(ks),-1,dtype=np.int64); tpos[hit]=order[first[idx[hit]]]
    return np.where(tpos>=0,tpos-np.arange(len(ks)),NONE)
def local_delta(delta,wi,rad=64):
    a,e=max(0,wi-rad),min(len(delta),wi+rad); d=delta[a:e]; d=d[d!=NONE]
    if not len(d): return None
    return collections.Counter(d.tolist()).most_common(1)[0][0]
def scan_window(mS,mT,wi,c=6):
    L=2*c+1; pat=mS[wi-c:wi+c+1]; cand=np.where(mT[:len(mT)-L+1]==pat[0])[0]
    hits=[int(p) for p in cand if np.array_equal(mT[p:p+L],pat)]
    return hits[0]+c if len(hits)==1 else None

S=open(sys.argv[1],"rb").read(); T=open(sys.argv[2],"rb").read()
segS,segT=segments(S),segments(T)
def mkv2f(sg):
    def f(v):
        for n,vm,vs,fo,fs in sg:
            if fs and vm<=v<vm+fs: return v-vm+fo
    return f
def mkf2v(sg):
    def f(o):
        for n,vm,vs,fo,fs in sg:
            if fs and fo<=o<fo+fs: return vm+o-fo
    return f
v2fS,f2vS=mkv2f(segS),mkf2v(segS); v2fT,f2vT=mkv2f(segT),mkf2v(segT)
wS,mS=masked(S); wT,mT=masked(T)
print("building map...",file=sys.stderr); dmap=build_map(mS,mT)

def word69(va): return int(wS[v2fS(va)//4])
def word61(va): return int(wT[v2fT(va)//4])
def dis(wd):
    for i in MD.disasm(struct.pack("<I",wd),0): return "%s %s"%(i.mnemonic,i.op_str)
    return "(data %#010x)"%wd
def map_va(va):
    wi=v2fS(va)//4; d=int(dmap[wi])
    if d==NONE:
        sw=scan_window(mS,mT,wi); d=(sw-wi) if sw is not None else local_delta(dmap,wi)
    if d is None: return None
    return f2vT((wi+d)*4)
def sx(v,b): return v-(1<<b) if v>>(b-1) else v
def btarget(va,wd):   # b/bl target
    if (wd&0x7c000000)==0x14000000 or (wd&0xfc000000)==0x94000000:
        return va+sx(wd&0x3ffffff,26)*4
    return None
def enc_b(src,dst,link=False):
    off=(dst-src)>>2; op=0x94000000 if link else 0x14000000
    return op|(off&0x3ffffff)

# foundation caves: (name, cave69_base, hook69_va, hook_new69, [body words])
CAVES=[
 ("mprotect", 0xfffffff0074fb440, 0xfffffff007395af0, 0x14059654,
   [0xf9400435,0xb9401029,0x721f053f,0x540000c1,0xaa15026a,0xf240355f,0x54000060,
    0x52800000,0x17fa69c8,0xb4000048,0x17fa69a3,0x17fa69a5]),
 ("ustk", 0xfffffff0074fb470, 0xfffffff007388854, 0x1405cb07,
   [0xf94083f6,0x9272c6d6,0xf90083f6,0x17fa34f7]),
]

cave61_base = 0xfffffff0075085b0   # 16-aligned start of n61 __TEXT_EXEC tail free space
cur = cave61_base
CW = {}
for name,c69,h69,hnew69,body in CAVES:
    n=len(body); c61=cur; cur=(cur+n*4+15)&~15
    hook_islink=(hnew69&0xfc000000)==0x94000000
    h61=map_va(h69)
    hook_new61=enc_b(h61,c61,hook_islink)
    print(f"\n=== cave {name}: n69 {c69:#x} -> n61 {c61:#x} ({n} words) ===")
    print(f"  hook {h69:#x}->{h61:#x}: [{dis(word69(h69))}] new n61 word {hook_new61:#010x} [{dis(hook_new61)} -> {c61:#x}]")
    out=[]
    for i,wd in enumerate(body):
        tgt=btarget(c69+i*4,wd)
        if tgt is not None and not (c69<=tgt<c69+n*4):   # external branch -> remap
            t61=map_va(tgt)
            ok = (int(mS[v2fS(tgt)//4])==int(mT[v2fT(t61)//4])) if t61 else False  # masked eq (ignore pc-rel fields)
            new=enc_b(c61+i*4,t61,(wd&0xfc000000)==0x94000000)
            out.append(new)
            print(f"  [{i:2}] ext {dis(wd):22} ->69 {tgt:#x}  ->61 {t61:#x} {'OK' if ok else 'MISMATCH!'}  new {new:#010x}")
        else:
            out.append(wd)  # intra-cave or non-branch: verbatim
    print("  n61 cave words:", " ".join("%#010x"%x for x in out))
    for i,wd in enumerate(out): CW[c61+i*4]=wd
import json; json.dump({hex(k):v for k,v in CW.items()}, open("cave_words_ustk_mprotect.json","w"), indent=1)
