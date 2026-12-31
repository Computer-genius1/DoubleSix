#!/usr/bin/env python3
# Assemble the Skeuse core-XNU foundation patch set onto the iPhone 6 (n61) kernelcache.
# usage: python3 assemble_n61.py <n69.raw> <n61.raw> <out.raw>
# Writes nothing unless every check passes: each site holds its expected original word,
# every branch lands where the n69->n61 mapping says, every cave region is still zero.
import sys, json, hashlib, struct, os
from doublesix_port_lib import Img, Mapper

S = Img(sys.argv[1]); T = Img(sys.argv[2]); OUT = sys.argv[3]
M = Mapper(S, T)
buf = bytearray(T.b)
errors, log = [], []

def off(va): return T.v2f(va)
def u32(va): return struct.unpack_from("<I", buf, off(va))[0]
def u64(va): return struct.unpack_from("<Q", buf, off(va))[0]
def put32(va, w): struct.pack_into("<I", buf, off(va), w)
def sx(v, b): return v - (1 << b) if v >> (b - 1) else v
def br_target(va, w):
    if (w & 0x7c000000) == 0x14000000 or (w & 0xfc000000) == 0x94000000:
        return va + sx(w & 0x3ffffff, 26) * 4
def is_bl(w): return (w & 0xfc000000) == 0x94000000
def chk(cond, msg):
    if not cond: errors.append(msg)

# (label, n69 VA, n61 VA, expected orig n61 word, new word). Single-word pokes.
SINGLE = [
 ("sr_base",0xfffffff007387570,0xfffffff0073946ec,0x52a3401b,0x52a6001b),
 ("sr_size",0xfffffff007387574,0xfffffff0073946f0,0x52a4c01a,0x52a2001a),
 ("sr_uid",0xfffffff007410e6c,0xfffffff00741dfe8,0x34000228,0x14000011),
 ("sr_cs",0xfffffff007410f1c,0xfffffff00741e098,0xd2800014,0x14000030),
 ("cs_kill_sig",0xfffffff00711ba84,0xfffffff007127cc8,0x37480108,0xd503201f),
 ("cs_kill_allow",0xfffffff00711bb30,0xfffffff007127d74,0x340007b6,0x1400003d),
 ("ps_adp_sz",0xfffffff00738a4c8,0xfffffff007397648,0x321c07e2,0x321d07e2),
 ("ps_zero_mac_sz",0xfffffff00738a508,0xfffffff007397688,0xf900a7e8,0xf900a7ff),
 ("ps_zero_mac",0xfffffff00738a510,0xfffffff007397690,0xf900abe8,0xf900abff),
 ("ps_zero_coal_sz",0xfffffff00738a518,0xfffffff007397698,0xf900afe8,0xf900afff),
 ("ps_zero_coal",0xfffffff00738a520,0xfffffff0073976a0,0xf900b3e8,0xf900b3ff),
 ("ps_zero_pers_sz",0xfffffff00738a528,0xfffffff0073976a8,0xf900b7e8,0xf900b7ff),
 ("ps_zero_pers",0xfffffff00738a530,0xfffffff0073976b0,0xf900bbe8,0xf900bbff),
 ("ps_attr_sz",0xfffffff00738a54c,0xfffffff0073976cc,0x321b07e2,0x52800782),
 ("ps_bzero_off",0xfffffff00738a5d8,0xfffffff007397758,0x91018260,0x9100f260),
 ("ps_bzero_sz",0xfffffff00738a5dc,0xfffffff00739775c,0x321b03e1,0x52800881),
 ("csops_mac_bypass",0xfffffff00739a684,0xfffffff0073a7804,0x35003876,0xd503201f),
 ("csops_csvalid_bypass",0xfffffff00739aa18,0xfffffff0073a7b98,0x34000848,0xd503201f),
 ("rootfs_rw_remount",0xfffffff0071bd518,0xfffffff0071ca6a0,0x3941c508,0xaa1f03e8),
 ("mmap_fixed_addr_4k",0xfffffff007395394,0xfffffff0073a2514,0x8a1c016c,0x9274cf8c),
 ("hdr_cs_valid_nop",0xfffffff0073fc8ec,0xfffffff007409a68,0x340000a0,0xd503201f),
 ("hdr_cs_tainted_nop",0xfffffff0073fc8f4,0xfffffff007409a70,0x37000068,0xd503201f),
 ("load_machfile_resid",0xfffffff0073fc1c8,0xfffffff007409344,0x34000108,0x14000008),
 ("mig2878_xml",0xfffffff0074c7628,0xfffffff0074d47a8,0x320003e8,0x1400000a),
 ("gtod_copyout",0xfffffff0073b4514,0xfffffff0073c1690,0xf9400a61,0xd2800001),
 ("gtod_earlyout",0xfffffff0073b42fc,0xfffffff0073c1478,0xf9400a68,0xd2800008),
 ("bsdthread_tsd0",0xfffffff00740692c,0xfffffff007413aa8,0xb9403127,0x52800007),
 ("memstat_stride",0xfffffff0073b0380,0xfffffff0073bd500,0x321d07e9,0x52800289),
 ("memstat_state_off",0xfffffff0073b098c,0xfffffff0073bdb0c,0xb900154e,0xb900114e),
 ("memstat_ptr_step",0xfffffff0073b0990,0xfffffff0073bdb10,0x9100614a,0x9100514a),
 ("memstat_byte_step",0xfffffff0073b0994,0xfffffff0073bdb14,0x91006318,0x91005318),
 ("amfi_inherit_ipc",0xfffffff006489c9c,0xfffffff0064adc9c,0x320003f5,0x52800015),
 ("hid_queuesize",0xfffffff0064abb08,0xfffffff0064cfb08,0x1a808294,0xd503201f),
 ("hid_getlen_top",0xfffffff0064a9830,0xfffffff0064cd830,0x91007114,0x91008114),
 ("hid_getlen_child",0xfffffff0064a9874,0xfffffff0064cd874,0xd1007114,0xd1004114),
 ("wifi_ent_mov",0xfffffff0067ff528,0xfffffff0067e6528,0xa9be4ff4,0x52800020),
 ("wifi_ent_ret",0xfffffff0067ff52c,0xfffffff0067e652c,0xa9017bfd,0xd65f03c0),
]

# Hooks that branch into a cave: (label, n61 VA, expected orig n61 word, new word, expected target, link?)
HOOKS = [
 ("mprotect_hook",   0xfffffff0073a2c70, 0xb4000068, 0x14059650, 0xfffffff0075085b0, False),
 ("ustk_hook",       0xfffffff0073959d4, 0xf94083f6, 0x1405cb03, 0xfffffff0075085e0, False),
 ("mmap_len_hook",   0xfffffff0073a2144, 0xf9004bfc, 0x1405992f, 0xfffffff007508600, False),
 ("mmap_fourk_hook", 0xfffffff0073a27a4, 0x97f65a24, 0x9405979f, 0xfffffff007508620, True),
 ("mmap_phase_check",0xfffffff0073a2210, 0x8a1c014b, 0x140599d2, 0xfffffff007508958, False),
 ("commpage_hook",   0xfffffff0070d7904, 0x8b090108, 0x1410c41f, 0xfffffff007508980, False),
]

# Sandbox platform_sandbox op_table words (u32 holding two u16 ops), and sysent[365] pointer.
SANDBOX = [(0xfffffff0062f5164, 0x00ed00ee, 0x00ed00f9),
           (0xfffffff0062f5204, 0x00b600f9, 0x00f900f9),
           (0xfffffff0062f5208, 0x00f900b4, 0x00f900f9)]
SYSENT = (0xfffffff007074830, 0xfffffff0073c8d04, 0xfffffff0073c8ce4)

# Cave bodies: ustk/mprotect + mmap from the port scripts' JSON; commpage cave is 3 words.
CAVE = {}
for fn in ("cave_words_ustk_mprotect.json", "cave_words_mmap.json"):
    for k, v in json.load(open(fn)).items(): CAVE[int(k, 16)] = v
CAVE.update({0xfffffff007508980: 0x8b090108, 0xfffffff007508984: 0x91400508, 0xfffffff007508988: 0x17ef3be0})

# 1) preflight: originals, branch targets, cave space is empty
for lbl, n69, va, orig, new in SINGLE:
    cur = u32(va); chk(cur == orig, f"{lbl}: n61 {va:#x} is {cur:#010x}, expected {orig:#010x}")
    if br_target(n69, new) is not None:
        exp = M.map_va(br_target(n69, new))
        chk(exp is not None and br_target(va, new) == exp,
            f"{lbl}: branch target {br_target(va,new) and hex(br_target(va,new))} != mapped {exp and hex(exp)}")
for lbl, va, orig, new, tgt, link in HOOKS:
    cur = u32(va); chk(cur == orig, f"{lbl}: hook {va:#x} is {cur:#010x}, expected {orig:#010x}")
    chk(br_target(va, new) == tgt, f"{lbl}: hook word {new:#010x} targets {br_target(va,new) and hex(br_target(va,new))}, expected {tgt:#x}")
    chk(is_bl(new) == link, f"{lbl}: link flag mismatch")
for va in CAVE:
    chk(u32(va) == 0, f"cave slot {va:#x} not empty ({u32(va):#010x})")
for va, orig, new in SANDBOX:
    chk(u32(va) == orig, f"sandbox {va:#x} is {u32(va):#010x}, expected {orig:#010x}")
sva, sorig, snew = SYSENT
chk(u64(sva) == sorig, f"sysent {sva:#x} is {u64(sva):#x}, expected {sorig:#x}")

if errors:
    print("PREFLIGHT FAILED, nothing written:", file=sys.stderr)
    for e in errors: print("  -", e, file=sys.stderr)
    sys.exit(1)
print("preflight OK", file=sys.stderr)

# 2) apply
for lbl, n69, va, orig, new in SINGLE: put32(va, new)
for lbl, va, orig, new, tgt, link in HOOKS: put32(va, new)
for va, w in CAVE.items(): put32(va, w)
for va, orig, new in SANDBOX: put32(va, new)
struct.pack_into("<Q", buf, off(sva), snew)

# 3) post-verify: re-read everything
for lbl, n69, va, orig, new in SINGLE: chk(u32(va) == new, f"post {lbl}")
for lbl, va, orig, new, tgt, link in HOOKS: chk(u32(va) == new and br_target(va, new) == tgt, f"post {lbl}")
for va, w in CAVE.items(): chk(u32(va) == w, f"post cave {va:#x}")
for va, orig, new in SANDBOX: chk(u32(va) == new, f"post sandbox {va:#x}")
chk(u64(sva) == snew, "post sysent")
if errors:
    print("POST-VERIFY FAILED", file=sys.stderr)
    for e in errors: print("  -", e, file=sys.stderr)
    sys.exit(2)

# only the bytes we intended to change differ from stock n61
changed = sum(1 for a, b in zip(T.b, buf) if a != b)
open(OUT, "wb").write(bytes(buf))
digest = hashlib.sha256(bytes(buf)).hexdigest()
print(f"singles {len(SINGLE)}, hooks {len(HOOKS)}, cave words {len(CAVE)}, sandbox 3, sysent 1")
print(f"bytes changed vs stock n61: {changed}")
print(f"wrote {OUT}")
print(f"sha256 {digest}")
