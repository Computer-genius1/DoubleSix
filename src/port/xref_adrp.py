import sys, struct
from doublesix_port_lib import Img
def refs(I, target_lo, target_hi):
    """Find adrp+add/ldr pairs whose computed address falls in [lo,hi). Returns list of (adrp_va, use_va, addr)."""
    out=[]
    for s in I.seg:
        if not s[0].startswith(("__TEXT_EXEC","__PLK_TEXT","__TEXT")) or s[4]==0: continue
        fo,fs,vm=s[3],s[4],s[1]
        for off in range(0,fs-8,4):
            w=struct.unpack_from("<I",I.b,fo+off)[0]
            if (w&0x9f000000)!=0x90000000: continue           # adrp
            rd=w&0x1f
            imm=((w>>29)&3)|(((w>>5)&0x7ffff)<<2)
            if imm&(1<<20): imm-=1<<21
            pc=vm+off; page=((pc>>12)+imm)<<12
            if not (target_lo-0x1000 <= page <= target_hi): continue
            nxt=struct.unpack_from("<I",I.b,fo+off+4)[0]
            # add xN, xRd, #imm12 (0x91000000) or ldr xN,[xRd,#imm] (0xf9400000/0xb9400000)
            if (nxt&0xffc00000)==0x91000000 and ((nxt>>5)&0x1f)==rd:
                addr=page+((nxt>>10)&0xfff)
            elif ((nxt&0xffc00000)==0xf9400000 or (nxt&0xffc00000)==0xb9400000) and ((nxt>>5)&0x1f)==rd:
                addr=page+((nxt>>10)&0xfff)*(8 if (nxt&0xffc00000)==0xf9400000 else 4)
            else: continue
            if target_lo<=addr<target_hi: out.append((pc, pc+4, addr))
    return out
if __name__=="__main__":
    I=Img(sys.argv[1]); lo,hi=int(sys.argv[2],16),int(sys.argv[3],16)
    for a,u,ad in refs(I,lo,hi): print(f"{a:#x} use {u:#x} -> {ad:#x}")
