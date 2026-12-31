"""Shared helpers for the DoubleSix (Skeuse n69->n61) kernel patch port."""
import struct, collections
import numpy as np
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
_MD = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
NONE = np.iinfo(np.int64).min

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
_K=6
def _keys(m):
    m64=m.astype(np.uint64); k=np.zeros(len(m)-_K+1,dtype=np.uint64)
    for j in range(_K): k=k*np.uint64(0x100000001b3)^m64[j:len(m)-_K+1+j]
    nz=np.zeros(len(k),dtype=np.int32)
    for j in range(_K): nz+=(m[j:len(m)-_K+1+j]!=0)
    k[nz<4]=0; return k
def build_map(ms,mt):
    ks,kt=_keys(ms),_keys(mt); order=np.argsort(kt,kind="stable"); kts=kt[order]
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
def dis1(wd):
    for i in _MD.disasm(struct.pack("<I",wd),0): return "%s %s"%(i.mnemonic,i.op_str)
    return "(data %#010x)"%wd

class Img:
    def __init__(self, path):
        self.b=open(path,"rb").read(); self.seg=segments(self.b); self.w,self.m=masked(self.b)
    def v2f(self,v):
        for n,vm,vs,fo,fs in self.seg:
            if fs and vm<=v<vm+fs: return v-vm+fo
    def f2v(self,o):
        for n,vm,vs,fo,fs in self.seg:
            if fs and fo<=o<fo+fs: return vm+o-fo
    def seg_of(self,v):
        for s in self.seg:
            if s[4] and s[1]<=v<s[1]+s[4]: return s
    def u32(self,va): return int(np.frombuffer(self.b[self.v2f(va):self.v2f(va)+4],dtype="<u4")[0])
    def u64(self,va): return int(np.frombuffer(self.b[self.v2f(va):self.v2f(va)+8],dtype="<u8")[0])
    def mword(self,va): return int(self.m[self.v2f(va)//4])

class Mapper:
    def __init__(self, src: Img, tgt: Img):
        self.S, self.T = src, tgt
        self.dmap = build_map(src.m, tgt.m)
    def map_va(self, va):
        wi=self.S.v2f(va)//4; d=int(self.dmap[wi])
        if d==NONE:
            sw=scan_window(self.S.m,self.T.m,wi); d=(sw-wi) if sw is not None else local_delta(self.dmap,wi)
        return self.T.f2v((wi+d)*4) if d is not None else None
