#!/usr/bin/env python3
# Port the two interacting mmap caves as ONE block with a uniform shift:
# intra-block branches (inter-cave, ext redirects, loops) stay verbatim; only block-exit
# branches (back to functions, bl to kernel routines) are remapped via the word map.
import struct, collections, sys
import numpy as np
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
MD = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
def segments(b):
    nc=struct.unpack_from("<I",b,16)[0]; o=32; out=[]
    for _ in range(nc):
        c,sz=struct.unpack_from("<II",b,o)
        if c==0x19:
            nm=b[o+8:o+24].rstrip(b"\0").decode(); vm,vs,fo,fs=struct.unpack_from("<QQQQ",b,o+24); out.append((nm,vm,vs,fo,fs))
        o+=sz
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
    return collections.Counter(d.tolist()).most_common(1)[0][0] if len(d) else None
def scan_window(mS,mT,wi,c=6):
    L=2*c+1; pat=mS[wi-c:wi+c+1]; cand=np.where(mT[:len(mT)-L+1]==pat[0])[0]
    hits=[int(p) for p in cand if np.array_equal(mT[p:p+L],pat)]; return hits[0]+c if len(hits)==1 else None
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
def map_va(va):
    wi=v2fS(va)//4; d=int(dmap[wi])
    if d==NONE:
        sw=scan_window(mS,mT,wi); d=(sw-wi) if sw is not None else local_delta(dmap,wi)
    return f2vT((wi+d)*4) if d is not None else None
def masked_at(buf, v2f, va): return int(np.frombuffer(buf[v2f(va):v2f(va)+4],dtype="<u4")[0]) if False else None
def sx(v,b): return v-(1<<b) if v>>(b-1) else v
def btarget(va,wd):
    if (wd&0x7c000000)==0x14000000 or (wd&0xfc000000)==0x94000000: return va+sx(wd&0x3ffffff,26)*4
    return None
def enc_b(src,dst,link): return (0x94000000 if link else 0x14000000)|(((dst-src)>>2)&0x3ffffff)
def mval(buf,v2f,va):  # masked word at va (for verify)
    w=int(np.frombuffer(buf[v2f(va):v2f(va)+4],dtype="<u4")[0]); _,mm=masked(struct.pack("<I",w)); return int(mm[0])

CAVE1_69=0xfffffff0074fb480
cave1=[0xf9004bfc,0xf94006e8,0xf90043e8,0x17fa66cf,0x00000000,0x00000000,0x00000000,0x00000000,0x36700ae3,0xf9403be9,0xf94043ea,0x913ffd4a,0x9274cd4a,0xb4000a4a,0x8b0a012b,0xaa0b012c,0xf240359f,0x540009c0,0xf2402d3f,0x54000981,0xd10303ff,0xa90853f3,0xa9095bf5,0xa90a63f7,0xa90b7bfd,0x9102c3fd,0xa90107e0,0xa9020fe2,0xa90317e4,0xa9041fe6,0xf940002c,0xf90033ec,0x8b090193,0x8b0a0274,0xa90553f3,0x8b0900ad,0xf90037ed,0xd287fff7,0xf240367f,0x54000140,0x8b170275,0x9272c6b5,0xeb1402bf,0x9a9492b5,0xaa1303e0,0xcb1302a1,0xf94037e2,0x94000031,0x350004c0,0xa94553f3,0x8b170275,0x9272c6b5,0x9272c696,0xeb1502df,0x54000209,0xf9003bf5,0xb940c3ec,0xb940c7ed,0x290037ec,0xf9400be0,0x9101c3e1,0xcb1502c2,0xf94017e3,0xf9401be4,0xf94037e5,0x8b1500a5,0xcb1300a5,0xa9441fe6,0x97f0c5cd,0x35000220,0xa94553f3,0xf240369f,0x540001a0,0x9272c696,0x8b170275,0x9272c6b5,0xeb1502df,0x54000103,0xaa1603e0,0xcb160281,0xf94037e2,0x8b160042,0xcb130042,0x9400000d,0x35000040,0x52800000,0xf9400fe1,0xf94033ec,0xf900002c,0xa94853f3,0xa9495bf5,0xa94a63f7,0xa94b7bfd,0x910303ff,0xd65f03c0,0x17f0c5b2,0xd10103ff,0xa90153f3,0xa90263f5,0xa9037bfd,0xaa0003f3,0xaa0103f4,0xaa0203f5,0x52800018,0xd102c3a9,0xf9003933,0xb940c12c,0xb940c52d,0x290037ec,0xf9400920,0x9101c121,0xaa1403e2,0xf9401523,0x9271f863,0xb27e0063,0xf9401924,0xaa1503e5,0xa9441d26,0x97f0c59b,0x34000180,0x71000c1f,0x54000141,0x35000138,0x52800038,0xd102c3a9,0xf9400920,0x9272c661,0x91401022,0x52800003,0x97f0ae9e,0x17ffffe6,0xa94153f3,0xa94263f5,0xa9437bfd,0x910103ff,0xd65f03c0]
# apply the two _ext overwrites (intra-block redirects): word (0x4c0-0x480)/4=16, (0x55c-0x480)/4=55
cave1[16]=0x140000b0; cave1[55]=0x1400008e
CAVE2_69=0xfffffff0074fb780
cave2=[0xf940002d,0xaa0d018c,0xf240359f,0x54fff380,0x17ffff4e,0xf94037ed,0xcb0d026d,0xf24035bf,0x54000061,0xf9003bf5,0x17ffff6e,0xaa1503e0,0xd2880001,0xf94037e2,0x8b150042,0xcb130042,0x97ffff90,0x35fff0a0,0x914012b5,0xeb1602bf,0x54fffee3,0x17ffff71,0x8a1c014b,0xb400008b,0x37600099,0xf2402f9f,0x54000041,0x17fa662d,0x17fa662a]
BLK_END_69 = CAVE2_69 + len(cave2)*4

C1 = 0xfffffff007508600   # 16-aligned, after mprotect/ustk caves
SHIFT = C1 - CAVE1_69
in_block = lambda t: CAVE1_69 <= t < BLK_END_69

def port_cave(name, base69, body):
    base61 = base69 + SHIFT
    out=[]; notes=[]
    for i,wd in enumerate(body):
        va69=base69+i*4; tgt=btarget(va69,wd)
        if tgt is None:
            out.append(wd); continue
        link=(wd&0xfc000000)==0x94000000
        if in_block(tgt):
            out.append(enc_b(base61+i*4, tgt+SHIFT, link))  # intra-block: same delta
        else:
            t61=map_va(tgt)
            ok = (t61 is not None) and (mval(S,v2fS,tgt)==mval(T,v2fT,t61))
            out.append(enc_b(base61+i*4, t61, link) if t61 else wd)
            notes.append(f"    [{i:3}] exit {('bl' if link else 'b'):2} ->69 {tgt:#x} ->61 {t61 and hex(t61)} {'OK' if ok else 'MISMATCH'}")
    print(f"\n=== {name}: n69 {base69:#x} -> n61 {base61:#x} ({len(body)} words) ===")
    for n in notes: print(n)
    print("    n61 words:", " ".join("%08x"%x for x in out))
    return base61,out

import json
_CW={}
for _nm,_b69,_body in (("mmap_fourk_cave",CAVE1_69,cave1),("mmap_misphase_cave",CAVE2_69,cave2)):
    _b61,_out=port_cave(_nm,_b69,_body)
    for _i,_wd in enumerate(_out): _CW[hex(_b61+_i*4)]=_wd
json.dump(_CW, open("cave_words_mmap.json","w"), indent=1)

# hooks into the block: target offset within block is preserved by SHIFT
HOOKS=[("mmap_len_hook",0xfffffff007394fc4,0x1405992f,False),
       ("mmap_fourk_hook",0xfffffff007395624,0x9405979f,True),
       ("mmap_phase_check",0xfffffff007395090,0x140599d2,False)]
print("\n=== hooks ===")
for name,h69,hnew69,link in HOOKS:
    tgt69=btarget(h69,hnew69); h61=map_va(h69); tgt61=tgt69+SHIFT
    print(f"  {name}: {h69:#x}->{h61:#x}  ->block {tgt69:#x}->{tgt61:#x}  new {enc_b(h61,tgt61,link):#010x}  (in_block={in_block(tgt69)})")
