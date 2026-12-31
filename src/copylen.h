/* How many bytes at a function's start can be moved to a trampoline: whole instructions covering at least `need` bytes, none of which uses the
 * program counter or ends the function early. 0 = cannot be hooked this way. Checked against capstone by test_copylen.py. */
static int ms_copylen(const unsigned char *f, int thumb, int need) {
    int n = 0;
    while (n < need) {
        const unsigned char *p = f + n;
        if (!thumb) {
            unsigned w = p[0] | p[1] << 8 | p[2] << 16 | (unsigned)p[3] << 24, op = w >> 25 & 7;
            if (w >> 28 == 15 || op == 5 || op == 7) return 0;                                   /* unconditional space, b/bl, coprocessor/svc */
            if ((w & 0x0ff000f0) == 0x01200010 || (w & 0x0ff000f0) == 0x01200030) return 0;      /* bx, blx */
            if (op == 4) { if ((w >> 16 & 15) == 15 || w & 0x8000) return 0; }                   /* ldm/stm with pc */
            else if ((w & 0x0fb00000) == 0x03000000) { if ((w >> 12 & 15) == 15) return 0; }     /* movw/movt */
            else {
                if ((w >> 12 & 15) == 15 || (w >> 16 & 15) == 15) return 0;
                if (op != 1 && op != 2 && ((w & 15) == 15 || (w >> 8 & 15) == 15)) return 0;
            }
            n += 4; continue;
        }
        unsigned h = p[0] | p[1] << 8;
        if (h < 0xe800) {
            if ((h & 0xf800) == 0x4800 || (h & 0xf800) == 0xa000) return 0;                      /* ldr =, adr */
            if ((h & 0xf000) == 0xd000 || (h & 0xf800) == 0xe000) return 0;                      /* b<cond>, svc, b */
            if ((h & 0xf500) == 0xb100 || (h & 0xff00) == 0xbd00) return 0;                      /* cbz, pop {pc} */
            if ((h & 0xff00) == 0xbf00 && h & 15) return 0;                                      /* it */
            if ((h & 0xff00) == 0xbe00 || (h & 0xff00) == 0x4700) return 0;                      /* bkpt, bx/blx */
            if ((h & 0xfc00) == 0x4400 && ((h >> 3 & 15) == 15 || ((h >> 4 & 8) | (h & 7)) == 15)) return 0;   /* add/cmp/mov with pc */
            n += 2; continue;
        }
        unsigned g = p[2] | p[3] << 8, rn = h & 15;
        if ((h & 0xf800) == 0xf000) {
            if (g & 0x8000) return 0;                                                            /* branches, barriers, msr */
            if ((h & 0xfbff) == 0xf20f || (h & 0xfbff) == 0xf2af) return 0;                      /* adr.w */
        } else if ((h & 0xfe00) == 0xe800) {
            if (rn == 15 || ((h & 0x0040) == 0 && g & 0x8000 && h & 0x0010)) return 0;           /* ldrd =, tbb; ldm with pc */
        } else if ((h & 0xfe00) == 0xf800) {
            if (rn == 15 || ((h & 0x0110) == 0x0010 && g >> 12 == 15 && (h & 0x0060) == 0x0040)) return 0;      /* ldr.w =; ldr.w pc */
        } else if ((h & 0xfe00) == 0xec00 && rn == 15) return 0;                                 /* vldr = */
        n += 4;
    }
    return n;
}
/* writes "jump to `to`" for a function at address `at`; returns its length */
static int ms_jump(unsigned char *d, unsigned at, int thumb, unsigned to) {
    int n = 0;
    if (!thumb) { d[0] = 0x04; d[1] = 0xf0; d[2] = 0x1f; d[3] = 0xe5; n = 4; }          /* ldr pc, [pc, #-4] */
    else {
        if (at & 2) { d[0] = 0x00; d[1] = 0xbf; n = 2; }                                 /* nop: the word below must be 4-aligned */
        d[n] = 0xdf; d[n + 1] = 0xf8; d[n + 2] = 0x00; d[n + 3] = 0xf0; n += 4;          /* ldr.w pc, [pc] */
    }
    d[n] = to; d[n + 1] = to >> 8; d[n + 2] = to >> 16; d[n + 3] = to >> 24;
    return n + 4;
}
/* what an earlier ms_jump at the start of f points to, or 0 */
static unsigned ms_jump_target(const unsigned char *f, unsigned at, int thumb) {
    unsigned char w[10]; int n = ms_jump(w, at, thumb, 0) - 4;
    for (int i = 0; i < n; i++) if (f[i] != w[i]) return 0;
    return f[n] | f[n + 1] << 8 | f[n + 2] << 16 | (unsigned)f[n + 3] << 24;
}
