/* skeuse_vsynctruth_n61.c -- backboardd observer, FILL OFF. One line per event, nothing sampled: the older probes'
 * print cutoffs were read as "one vblank then silence". Calls pass through unchanged, with one exception:
 * the contiguity kernel fails CA's 2nd and later screen buffers (~16 s into boot), so POOL of them are reserved at load
 * and handed out for exactly matching requests. POOL 0 = pure observer.
 *   P    reserve attempt: surface id, 0 = failed
 *   H    pool taken over from before a respring (kept alive by doublesix_fbhold), or that helper started
 *   E/D  vsync enable/disable   T  real vsync tick (kernel counter)   B  SwapBegin
 *   L    SwapSetLayer: layer, surface id, h1 = slider band checksum, h2 = rest of screen checksum
 *   N    after each tick: CA's next-update time as raw double (7ff00000 = +INF, nothing pending) and its disable countdown
 *   W    what the pool holds, on a change and every 30 s: brightest sampled value per buffer (0 = black), whether it was redrawn in the last second, backlight
 *   S    IOSurfaceCreate: requested size, resulting id (0 = allocation FAILED), from pool?, other settings, caller
 * -DQUIET keeps only the buffer pool (S, P lines): the per-frame checksums and log lines slow scrolling. It hooks nothing but
 * IOSurfaceCreate, because skeuse_ca_flush (GPU mode) only installs when it finds the other pointers untouched.
 * First field is mach ticks since load (24 MHz). Decode with vsynctruth_decode.py.
 */
#include <stdint.h>
#include <string.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <spawn.h>
#include <stdlib.h>
#include <unistd.h>

extern uint32_t _dyld_image_count(void);
extern const struct mach_header *_dyld_get_image_header(uint32_t i);
extern const char *_dyld_get_image_name(uint32_t i);
extern void *dlsym(void *, const char *);
extern void *dlopen(const char *, int);
extern int snprintf(char *, unsigned long, const char *, ...);
#define RTLD_DEFAULT ((void *)-2)

#define QC_NAME   "/System/Library/Frameworks/QuartzCore.framework/QuartzCore"
#define IOSURF    "/System/Library/PrivateFrameworks/IOSurface.framework/IOSurface"
#define LOG_PATH  "/var/mobile/Library/Logs/skeuse_fill.log"   /* same path deploy_vsyncfill.sh rotates and reads */
#define LOG_MAX   (32u << 20)
#define QC_TEXT   0x32d2c000u   /* unslid, 10B350 armv7s cache; all five pointers share one __DATA page */
#define CREAT_PTR 0x39794d00u   /* -> IOSurfaceCreate */
#define CREAT_FN  0x34fe7585u
#define HOLD_EXE  "/usr/libexec/doublesix_fbhold"
#define HOLD_FILE "/private/var/tmp/doublesix_fbhold"
#define POOL      3             /* CA rotates 3 screen buffers */
#define VSDIS_PTR 0x39794da0u
#define VSDIS_FN  0x34fdf251u
#define VSEN_PTR  0x39794db0u
#define VSEN_FN   0x34fdf239u
#define BEGIN_PTR 0x39794e00u
#define BEGIN_FN  0x34fdf1a1u
#define LAYER_PTR 0x39794e0cu
#define LAYER_FN  0x34fdf111u

typedef void (*vscb_fn)(uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
typedef int  (*vsen_fn)(void *, void *, void *);
typedef int  (*vsdis_fn)(void *);
typedef int  (*begin_fn)(void *, int *);
typedef int  (*layer_fn)(void *, int, void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);

static vsen_fn  g_en;
static vsdis_fn g_dis;
static begin_fn g_begin;
static layer_fn g_layer;
static vscb_fn  g_cb;
static void *(*g_create)(const void *);
static const void *(*g_dget)(const void *, const void *);
static unsigned char (*g_nget)(const void *, long, void *);
static struct { const char *sym; int want; const void **key; } g_k[] = {   /* CA's main-screen request, QuartzCore 0x32dfbebc */
    { "kIOSurfaceWidth", 750, 0 }, { "kIOSurfaceHeight", 1334, 0 }, { "kIOSurfaceAllocSize", 4042752, 0 },
    { "kIOSurfaceBytesPerRow", 3008, 0 }, { "kIOSurfaceBytesPerElement", 4, 0 },
    { "kIOSurfacePixelFormat", 0x42475241, 0 }, { "kIOSurfaceCacheMode", 0x400, 0 },
};
#define NK (sizeof g_k / sizeof *g_k)
static const void **g_ktile, **g_kregion, **g_kglobal;
static void *g_pool[POOL + 1];
static int g_npool;
static int (*g_fsync)(int);
static long (*g_refs)(const void *);
static void *(*g_retain)(const void *);
static uint64_t (*g_now)(void);
static uint64_t g_t0;
static void *(*g_base)(void *);
static unsigned long (*g_w)(void *), (*g_h)(void *), (*g_bpr)(void *);
static uint32_t (*g_id)(void *);
static int g_fd = -1;
static uint32_t g_bytes;

static void put(const char *b, int n) {
    if (g_fd < 0 || n <= 0) return;
    if (g_bytes > LOG_MAX) { write(g_fd, "LOG FULL\n", 9); g_fd = -1; return; }
    g_bytes += (uint32_t)n;
    write(g_fd, b, (unsigned long)n);
}
#define LOG(fmt, ...) do { char b_[224]; \
    put(b_, snprintf(b_, sizeof b_, "%llu " fmt "\n", (unsigned long long)(g_now() - g_t0), ##__VA_ARGS__)); } while (0)

/* FNV-1a over every other pixel of every `step`th row in [y0, y1) */
static uint32_t hash_rows(const uint8_t *p, unsigned long bpr, unsigned long w, unsigned long y0, unsigned long y1, unsigned long step) {
    uint32_t h = 2166136261u;
    for (unsigned long y = y0; y < y1; y += step) {
        const uint32_t *r = (const uint32_t *)(p + y * bpr);
        for (unsigned long x = 0; x < w; x += 2) h = (h ^ r[x]) * 16777619u;
    }
    return h;
}

static void w_vscb(uint32_t a0, uint32_t c_lo, uint32_t c_hi, uint32_t t_lo, uint32_t t_hi,
                   uint32_t d_lo, uint32_t d_hi, uint32_t refcon) {
    LOG("T %u", c_lo);
    g_cb(a0, c_lo, c_hi, t_lo, t_hi, d_lo, d_hi, refcon);
    /* refcon is CA's display timer: next-update double at +0xcc, disable countdown at +0xd4 (QuartzCore 0x32dfba80) */
    const uint32_t *tm = (const uint32_t *)(uintptr_t)refcon;
    if (tm) LOG("N next=%08x:%08x left=%u", tm[0xd0 / 4], tm[0xcc / 4], tm[0xd4 / 4]);
}

static int num(const void *dict, const void **key) {
    int v = -1;
    const void *n = dict && key ? g_dget(dict, *key) : 0;
    if (n) g_nget(n, 3 /* kCFNumberSInt32Type */, &v);
    return v;
}

/* a respring restarts backboardd: take the previous pool back from doublesix_fbhold. All or nothing. */
static int adopt(void) {
    void *(*lookup)(uint32_t) = (void *(*)(uint32_t))dlsym(RTLD_DEFAULT, "IOSurfaceLookup"); char b[128], *p = b;
    int f = open(HOLD_FILE, O_RDONLY); if (f < 0 || !lookup) return 0;
    long n = read(f, b, sizeof b - 1); close(f); if (n <= 0) return 0;
    b[n] = 0; int pid = (int)strtoul(p, &p, 10); if (pid <= 1 || (kill(pid, 0) && errno != EPERM)) return 0;   /* helper gone: the ids mean nothing */
    void *s[POOL];
    for (int i = 0; i < POOL; i++) {
        uint32_t id = (uint32_t)strtoul(p, &p, 10); s[i] = id ? lookup(id) : 0;
        if (!s[i] || g_w(s[i]) != 750 || g_h(s[i]) != 1334 || g_bpr(s[i]) != 3008) { LOG("H id=%u refused", id); return 0; }
    }
    for (int i = 0; i < POOL; i++) g_pool[i] = s[i];
    g_npool = POOL; LOG("H took over %u %u %u from pid %d", g_id(s[0]), g_id(s[1]), g_id(s[2]), pid); return 1;
}
static void hold(void) {
    char a[POOL][12], *av[POOL + 2] = { HOLD_EXE }, *env[] = { 0 }; posix_spawnattr_t at; pid_t pid = 0;
    for (int i = 0; i < POOL; i++) { snprintf(a[i], sizeof a[i], "%u", g_id(g_pool[i])); av[i + 1] = a[i]; }
    posix_spawnattr_init(&at); posix_spawnattr_setflags(&at, POSIX_SPAWN_SETPGROUP | POSIX_SPAWN_CLOEXEC_DEFAULT); posix_spawnattr_setpgroup(&at, 0);   /* own group: launchd kills backboardd's */
    int e = posix_spawn(&pid, HOLD_EXE, 0, &at, av, env); posix_spawnattr_destroy(&at); LOG("H spawn=%d pid=%d", e, (int)pid);
}

/* The panel went black after closing Camera with everything else alive: was a picture in the buffers, and was the backlight on? */
static void *watch(void *arg) {
    unsigned (*match)(unsigned, const void *) = dlsym(RTLD_DEFAULT, "IOServiceGetMatchingService"); const void *(*named)(const char *) = dlsym(RTLD_DEFAULT, "IOServiceMatching");
    const void *(*prop)(unsigned, const void *, const void *, unsigned) = dlsym(RTLD_DEFAULT, "IORegistryEntryCreateCFProperty"); const void *(*str)(const void *, const char *, unsigned) = dlsym(RTLD_DEFAULT, "CFStringCreateWithCString");
    const void *(*desc)(const void *) = dlsym(RTLD_DEFAULT, "CFCopyDescription"); unsigned char (*cstr)(const void *, char *, long, unsigned) = dlsym(RTLD_DEFAULT, "CFStringGetCString"); void (*rel)(const void *) = dlsym(RTLD_DEFAULT, "CFRelease");
    unsigned bl = match && named ? match(0, named("AppleARMBacklight")) : 0; const void *key = str ? str(0, "IODisplayParameters", 0x600) : 0;
    uint32_t old[POOL] = { 0 }; int was = -1;
    for (unsigned n = 0;; n++, sleep(1)) {
        int max[POOL] = { 0 }, moved[POOL], lit = 0;
        for (int i = 0; i < POOL && i < g_npool; i++) {
            const uint8_t *p = g_base(g_pool[i]); uint32_t h = 2166136261u; if (!p) continue;
            for (int y = 20; y < 1334; y += 64) for (int x = 3; x < 750; x += 16) { const uint8_t *c = p + y * 3008 + x * 4; for (int k = 0; k < 3; k++) if (c[k] > max[i]) max[i] = c[k]; h = (h ^ *(const uint32_t *)c) * 16777619u; }
            moved[i] = h != old[i]; old[i] = h; lit |= (max[i] > 24) << i;
        }
        if (g_npool < POOL || (lit == was && n % 30)) continue;
        was = lit; char d[1200] = "", b[1400]; int m = 0; const void *v = bl && prop && key ? prop(bl, key, 0, 0) : 0, *t = v && desc ? desc(v) : 0;
        if (t && cstr) cstr(t, d, sizeof d, 0x600);
        if (t && rel) rel(t);
        if (v && rel) rel(v);
        for (char *q = d; *q; q++) if (*q != '\n' && *q != '\t' && !(*q == ' ' && m && d[m - 1] == ' ')) d[m++] = *q;      /* one line */
        d[m] = 0;
        put(b, snprintf(b, sizeof b, "%llu W max=%d,%d,%d moved=%d%d%d backlight=%s\n", (unsigned long long)(g_now() - g_t0), max[0], max[1], max[2], moved[0], moved[1], moved[2], d));
    }
    return arg;
}

static void reserve(void) {
    if (!g_npool && adopt()) return;
    const void *(*mkd)(const void *, long, const void *, const void *) = dlsym(RTLD_DEFAULT, "CFDictionaryCreateMutable");
    void (*set)(const void *, const void *, const void *) = dlsym(RTLD_DEFAULT, "CFDictionarySetValue");
    const void *(*mkn)(const void *, long, const void *) = dlsym(RTLD_DEFAULT, "CFNumberCreate");
    const void *kcb = dlsym(RTLD_DEFAULT, "kCFTypeDictionaryKeyCallBacks"), *vcb = dlsym(RTLD_DEFAULT, "kCFTypeDictionaryValueCallBacks");
    const void **yes = dlsym(RTLD_DEFAULT, "kCFBooleanTrue");
    if (!mkd || !set || !mkn || !kcb || !vcb || !yes || !g_kglobal) { LOG("FAIL reserve syms"); return; }
    const void *d = mkd(0, 0, kcb, vcb);      /* dict and numbers leak: at most two calls per boot */
    for (unsigned i = 0; i < NK; i++) set(d, *g_k[i].key, mkn(0, 3, &g_k[i].want));
    set(d, *g_kglobal, *yes);
    while (g_npool < POOL) {
        void *p = g_create(d);
        LOG("P id=%u", p ? g_id(p) : 0);
        if (!p) break;
        g_pool[g_npool++] = p;
    }
    if (g_npool == POOL) hold();
    if (g_fsync && g_fd >= 0) g_fsync(g_fd);
}

static void *w_create(const void *dict) {
    static int retried;
    if (!retried) { retried = 1; if (g_npool < POOL) reserve(); }
    void *caller = __builtin_return_address(0), *r = 0;
    int v[NK], match = 1, tile = dict && g_ktile && g_dget(dict, *g_ktile), region = dict && g_kregion && g_dget(dict, *g_kregion);
    for (unsigned i = 0; i < NK; i++) match &= (v[i] = num(dict, g_k[i].key)) == g_k[i].want;
    /* the pool keeps its own reference, so a count of 1 means CA has released it */
    for (int i = 0; match && !tile && !r && i < g_npool; i++)
        if (g_refs(g_pool[i]) == 1) r = g_retain(g_pool[i]);
    int pool = r != 0;
    if (!r) r = g_create(dict);
    LOG("S w=%d h=%d size=%d id=%u pool=%d bpr=%d cache=0x%x tile=%d region=%d from=%p",
        v[0], v[1], v[2], r ? g_id(r) : 0, pool, v[3], v[6], tile, region, caller);
    return r;
}

static int w_vsen(void *fb, void *cb, void *refcon) {
    if (cb) g_cb = (vscb_fn)cb;
    int r = g_en(fb, cb ? (void *)w_vscb : cb, refcon);
    LOG("E ret=0x%x cb=%p", (unsigned)r, cb);
    return r;
}

static int w_vsdis(void *fb) {
    int r = g_dis(fb);
    LOG("D ret=0x%x", (unsigned)r);
    return r;
}

static int w_begin(void *fb, int *token) {
    int r = g_begin(fb, token);
    LOG("B ret=0x%x", (unsigned)r);
    return r;
}

static int w_layer(void *fb, int layer, void *surf, uint32_t s0, uint32_t s1, uint32_t s2, uint32_t s3,
                   uint32_t d0, uint32_t d1, uint32_t d2, uint32_t d3, uint32_t flags) {
    uint32_t id = 0, h1 = 0, h2 = 0;
    if (surf) {
        const uint8_t *p = g_base(surf);
        unsigned long w = g_w(surf), h = g_h(surf), bpr = g_bpr(surf);
        id = g_id(surf);
        if (p && h > 192 && bpr >= w * 4) {      /* 192 px = the 96 pt slide-to-unlock bar */
            h1 = hash_rows(p, bpr, w, h - 192, h, 4);
            h2 = hash_rows(p, bpr, w, 0, h - 192, 16);
        }
    }
    int r = g_layer(fb, layer, surf, s0, s1, s2, s3, d0, d1, d2, d3, flags);
    LOG("L l=%d id=%u h1=%08x h2=%08x ret=0x%x", layer, id, h1, h2, (unsigned)r);
    return r;
}

__attribute__((constructor))
static void init(void) {
    const char *(*progname)(void) = (const char *(*)(void))dlsym(RTLD_DEFAULT, "getprogname");
    if (!progname || strcmp(progname(), "backboardd")) return;
    int (*prot)(unsigned, uint32_t, uint32_t, int, int) =
        (int (*)(unsigned, uint32_t, uint32_t, int, int))dlsym(RTLD_DEFAULT, "vm_protect");
    unsigned *self = (unsigned *)dlsym(RTLD_DEFAULT, "mach_task_self_");
    g_now = (uint64_t (*)(void))dlsym(RTLD_DEFAULT, "mach_absolute_time");
    if (!prot || !self || !g_now) return;
    g_t0 = g_now();
    g_fd = open(LOG_PATH, O_WRONLY | O_CREAT | O_APPEND, 0644);

    const struct mach_header *qc = 0;
    for (uint32_t i = 0, n = _dyld_image_count(); i < n; i++) {
        const char *nm = _dyld_get_image_name(i);
        if (nm && !strcmp(nm, QC_NAME)) { qc = _dyld_get_image_header(i); break; }
    }
    void *ios = dlopen(IOSURF, 2 /* RTLD_NOW */);
    if (!qc || !ios) { LOG("FAIL qc=%d ios=%d", qc != 0, ios != 0); return; }
    *(void **)&g_base = dlsym(ios, "IOSurfaceGetBaseAddress");
    *(void **)&g_w    = dlsym(ios, "IOSurfaceGetWidth");
    *(void **)&g_h    = dlsym(ios, "IOSurfaceGetHeight");
    *(void **)&g_bpr  = dlsym(ios, "IOSurfaceGetBytesPerRow");
    *(void **)&g_id   = dlsym(ios, "IOSurfaceGetID");
    for (unsigned i = 0; i < NK; i++)
        if (!(g_k[i].key = dlsym(ios, g_k[i].sym))) { LOG("FAIL %s", g_k[i].sym); return; }
    g_ktile   = dlsym(ios, "kIOSurfaceBufferTileMode");
    g_kregion = dlsym(ios, "kIOSurfaceMemoryRegion");
    g_kglobal = dlsym(ios, "kIOSurfaceIsGlobal");
    *(void **)&g_refs   = dlsym(RTLD_DEFAULT, "CFGetRetainCount");
    *(void **)&g_retain = dlsym(RTLD_DEFAULT, "CFRetain");
    *(void **)&g_dget = dlsym(RTLD_DEFAULT, "CFDictionaryGetValue");
    *(void **)&g_nget = dlsym(RTLD_DEFAULT, "CFNumberGetValue");
    *(void **)&g_fsync = dlsym(RTLD_DEFAULT, "fsync");
    if (!g_base || !g_w || !g_h || !g_bpr || !g_id || !g_dget || !g_nget || !g_refs || !g_retain) { LOG("FAIL iosurface syms"); return; }

    uint32_t sl = (uint32_t)(uintptr_t)qc - QC_TEXT;
    void **en = (void **)(uintptr_t)(VSEN_PTR + sl), **dis = (void **)(uintptr_t)(VSDIS_PTR + sl);
    void **beg = (void **)(uintptr_t)(BEGIN_PTR + sl), **lay = (void **)(uintptr_t)(LAYER_PTR + sl);
    void **cre = (void **)(uintptr_t)(CREAT_PTR + sl);
    if (
#ifndef QUIET
        (uint32_t)(uintptr_t)*en != VSEN_FN + sl || (uint32_t)(uintptr_t)*dis != VSDIS_FN + sl ||
        (uint32_t)(uintptr_t)*beg != BEGIN_FN + sl || (uint32_t)(uintptr_t)*lay != LAYER_FN + sl ||
#endif
        (uint32_t)(uintptr_t)*cre != CREAT_FN + sl) {
        LOG("FAIL pointer mismatch, nothing hooked"); return;
    }
    if (prot(*self, (VSEN_PTR + sl) & ~0xfffu, 0x1000, 0, 3 /* R|W */)) { LOG("FAIL vm_protect"); return; }
    g_en = (vsen_fn)*en; g_dis = (vsdis_fn)*dis; g_begin = (begin_fn)*beg; g_layer = (layer_fn)*lay;
    *(void **)&g_create = *cre; *cre = (void *)w_create;
#ifndef QUIET
    *beg = (void *)w_begin;
    *en = (void *)w_vsen; *dis = (void *)w_vsdis; *lay = (void *)w_layer;
#endif
    LOG("ARMED slide=0x%x", sl);
    if (POOL) reserve();
    int (*thr)(void **, const void *, void *(*)(void *), void *) = dlsym(RTLD_DEFAULT, "pthread_create"); void *t; if (thr) thr(&t, 0, watch, 0);
}
