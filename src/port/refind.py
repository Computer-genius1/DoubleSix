#!/usr/bin/env python3
# Re-find Skeuse n69 (A9) kernel patch sites in the n61 (A8 / iPhone 6) kernelcache.
# Method (same as tools/port_kernel_n71.py): mask PC-relative/imm fields, build a
# unique-6-window word map n69->n61, map each patch VA across. Core-XNU functions are
# the same XNU-3789.42.2 source compiled the same way, so the instruction window matches.
import struct, collections, sys
import numpy as np
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

MD = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

def segments(b, base=0):
    ncmds = struct.unpack_from("<I", b, base + 16)[0]
    off, out = base + 32, []
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", b, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            name = b[off + 8:off + 24].rstrip(b"\0").decode()
            vm, vs, fo, fs = struct.unpack_from("<QQQQ", b, off + 24)
            out.append((name, vm, vs, fo, fs))
        off += sz
    return out

def masked(b):
    w = np.frombuffer(b[:len(b)//4*4], dtype="<u4").astype(np.uint32)
    m = w.copy()
    sel = (w & 0x7c000000) == 0x14000000; m[sel] = w[sel] & 0xfc000000
    sel = np.isin(w & 0x9f000000, [0x90000000, 0x10000000]); m[sel] = w[sel] & 0x9f00001f
    sel = ((w & 0xff000010) == 0x54000000) | ((w & 0x7e000000) == 0x34000000) | ((w & 0x3b000000) == 0x18000000)
    m[sel] = w[sel] & 0xff00001f
    sel = (w & 0x7e000000) == 0x36000000; m[sel] = w[sel] & 0xfff8001f
    sel = ((w & 0xff800000) == 0x91000000) | ((w & 0xbfc00000) == 0xb9400000) | ((w & 0xffc00000) == 0xf9400000) | ((w & 0xffc00000) == 0xf9000000) | ((w & 0xbfc00000) == 0xb9000000)
    m[sel] = w[sel] & 0xffc003ff
    hi = np.zeros_like(w, dtype=bool); hi[1:] = w[1:] == 0xfffffff0
    lo = np.zeros_like(hi); lo[:-1] = hi[1:]
    m[lo] = 0
    return w, m

K = 6
def keys(m):
    m64 = m.astype(np.uint64)
    k = np.zeros(len(m)-K+1, dtype=np.uint64)
    for j in range(K):
        k = k*np.uint64(0x100000001b3) ^ m64[j:len(m)-K+1+j]
    nz = np.zeros(len(k), dtype=np.int32)
    for j in range(K):
        nz += (m[j:len(m)-K+1+j] != 0)
    k[nz < 4] = 0
    return k

NONE = np.iinfo(np.int64).min
def build_map(ms, mt):
    ks, kt = keys(ms), keys(mt)
    order = np.argsort(kt, kind="stable"); kts = kt[order]
    uk, first, cnt = np.unique(kts, return_index=True, return_counts=True)
    idx = np.searchsorted(uk, ks); idx[idx >= len(uk)] = 0
    hit = (uk[idx] == ks) & (cnt[idx] == 1) & (ks != 0)
    tpos = np.full(len(ks), -1, dtype=np.int64); tpos[hit] = order[first[idx[hit]]]
    delta = np.where(tpos >= 0, tpos - np.arange(len(ks)), NONE)
    return delta

def local_delta(delta, wi, rad=64):
    a, e = max(0, wi-rad), min(len(delta), wi+rad)
    d = delta[a:e]; d = d[d != NONE]
    if not len(d): return None, 0
    c = collections.Counter(d.tolist()).most_common(1)
    return c[0][0], c[0][1]/max(1, len(d))

def mk_v2f(segs):
    def v2f(v):
        for n,vm,vs,fo,fs in segs:
            if fs and vm <= v < vm+fs: return v-vm+fo
    return v2f
def mk_f2v(segs):
    def f2v(f):
        for n,vm,vs,fo,fs in segs:
            if fs and fo <= f < fo+fs: return vm+f-fo
    return f2v

def scan_window(mS, mT, wi, c=6):
    """Find n69 masked window [wi-c, wi+c] uniquely in n61; return target center index or None."""
    L = 2*c+1
    pat = mS[wi-c:wi+c+1]
    cand = np.where(mT[:len(mT)-L+1] == pat[0])[0]
    hits = [int(p) for p in cand if np.array_equal(mT[p:p+L], pat)]
    if len(hits) == 1:
        return hits[0]+c
    return None  # 0 or ambiguous

def dis1(word):
    b = struct.pack("<I", word)
    for i in MD.disasm(b, 0): return "%s %s" % (i.mnemonic, i.op_str)
    return "(undecoded %#010x)" % word

# patch sites from tools/patch_kernelcache_se.py (n69 VAs, expected n69 word, intended new word)
ENTRIES = [
 ("mprotect_hook",      0xfffffff007395af0, 0xb4000068, 0x14059654),
 ("ps_adp_sz",          0xfffffff00738a4c8, 0x321c07e2, 0x321d07e2),
 ("ps_zero_mac_sz",     0xfffffff00738a508, 0xf900a7e8, 0xf900a7ff),
 ("ps_zero_mac",        0xfffffff00738a510, 0xf900abe8, 0xf900abff),
 ("ps_zero_coal_sz",    0xfffffff00738a518, 0xf900afe8, 0xf900afff),
 ("ps_zero_coal",       0xfffffff00738a520, 0xf900b3e8, 0xf900b3ff),
 ("ps_zero_pers_sz",    0xfffffff00738a528, 0xf900b7e8, 0xf900b7ff),
 ("ps_zero_pers",       0xfffffff00738a530, 0xf900bbe8, 0xf900bbff),
 ("ps_attr_sz",         0xfffffff00738a54c, 0x321b07e2, 0x52800782),
 ("ps_bzero_off",       0xfffffff00738a5d8, 0x91018260, 0x9100f260),
 ("ps_bzero_sz",        0xfffffff00738a5dc, 0x321b03e1, 0x52800881),
 ("ustk_hook",          0xfffffff007388854, 0xf94083f6, 0x1405cb07),
 ("load_machfile_resid",0xfffffff0073fc1c8, 0x34000108, 0x14000008),
 ("mig2811_route",      0xfffffff00715ec88, 0xa9be4ff4, 0x14001b90),
 ("mig2878_xml",        0xfffffff0074c7628, 0x320003e8, 0x1400000a),
 ("csops_mac_bypass",   0xfffffff00739a684, 0x35003876, 0xd503201f),
 ("csops_csvalid_bypass",0xfffffff00739aa18, 0x34000848, 0xd503201f),
 ("rootfs_rw_remount",  0xfffffff0071bd518, 0x3941c508, 0xaa1f03e8),
 ("mmap_len_hook",      0xfffffff007394fc4, 0xf9004bfc, 0x1405992f),
 ("mmap_fourk_hook",    0xfffffff007395624, 0x97f65da8, 0x9405979f),
 ("mmap_phase_check",   0xfffffff007395090, 0x8a1c014b, 0x140599d2),
 ("mmap_fixed_addr_4k", 0xfffffff007395394, 0x8a1c016c, 0x9274cf8c),
 ("hdr_cs_valid_nop",   0xfffffff0073fc8ec, 0x340000a0, 0xd503201f),
 ("hdr_cs_tainted_nop", 0xfffffff0073fc8f4, 0x37000068, 0xd503201f),
]
ENTRIES = [  # batch 3
 ("gtod_copyout",       0xfffffff0073b4514, 0xf9400a61, 0xd2800001),
 ("gtod_earlyout",      0xfffffff0073b42fc, 0xf9400a68, 0xd2800008),
 ("bsdthread_tsd0",     0xfffffff00740692c, 0xb9403127, 0x52800007),
 ("memstat_stride",     0xfffffff0073b0380, 0x321d07e9, 0x52800289),
 ("memstat_state_off",  0xfffffff0073b098c, 0xb900154e, 0xb900114e),
 ("memstat_ptr_step",   0xfffffff0073b0990, 0x9100614a, 0x9100514a),
 ("memstat_byte_step",  0xfffffff0073b0994, 0x91006318, 0x91005318),
 ("amfi_inherit_ipc",   0xfffffff006489c9c, 0x320003f5, 0x52800015),   # kext (AMFI)
 ("hid_queuesize",      0xfffffff0064abb08, 0x1a808294, 0xd503201f),   # kext (HID)
 ("hid_getlen_top",     0xfffffff0064a9830, 0x91007114, 0x91008114),   # kext (HID)
 ("hid_getlen_child",   0xfffffff0064a9874, 0xd1007114, 0xd1004114),   # kext (HID)
 ("wifi_ent_mov",       0xfffffff0067ff528, 0xa9be4ff4, 0x52800020),   # kext (Apple80211)
 ("wifi_ent_ret",       0xfffffff0067ff52c, 0xa9017bfd, 0xd65f03c0),   # kext (Apple80211)
]

def sx(v, b): return v-(1<<b) if v>>(b-1) else v
def kind_of(va, new):
    if (new & 0x7c000000) == 0x14000000:      # b
        tgt = va + sx(new & 0x3ffffff, 26)*4
    elif (new & 0xfc000000) == 0x94000000:    # bl
        tgt = va + sx(new & 0x3ffffff, 26)*4
    else:
        return "self"                          # nop/const/reg: apply as-is
    return "CAVE" if 0xfffffff0074f0000 <= tgt < 0xfffffff007500000 else "flip"

S = open(sys.argv[1], "rb").read()   # n69.raw
T = open(sys.argv[2], "rb").read()   # n61.raw
segS, segT = segments(S), segments(T)
v2fS, f2vS = mk_v2f(segS), mk_f2v(segS)
v2fT, f2vT = mk_v2f(segT), mk_f2v(segT)
wS, mS = masked(S); wT, mT = masked(T)
print("building word map n69->n61 (%d words)..." % len(mS), file=sys.stderr)
dmap = build_map(mS, mT)

print(f"{'label':14} {'n69 VA':>12} {'n69 word':>10} exp? {'n61 VA':>12} {'n61 word':>10}  how    n69 insn / n61 insn")
for label, va, exp, new in ENTRIES:
    foS = v2fS(va); wi = foS//4
    cur = int(wS[wi])
    expok = "OK " if cur == exp else "MISS"
    d = int(dmap[wi])
    how = "direct"
    if d == NONE:
        sw = scan_window(mS, mT, wi)
        if sw is not None:
            d = sw - wi; how = "scan"
        else:
            ld, conf = local_delta(dmap, wi)
            if ld is None: print(f"{label:14} {va:#012x} {cur:#010x} {expok}  <no match>"); continue
            d = ld; how = "local%.0f%%?" % (conf*100)
    wi61 = wi + d
    fo61 = wi61*4; va61 = f2vT(fo61); cur61 = int(wT[wi61])
    same = "==" if dis1(cur) == dis1(cur61) else "!="
    print(f"{label:20} {va:#012x} {expok} {va61:#012x} {cur61:#010x} {kind_of(va,new):4} {how:9} [{dis1(cur)}] {same} [{dis1(cur61)}]")
