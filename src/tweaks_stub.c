/* n61: what the 6S tweak loader (Skeuse/tools/skeuse_tweaks.c) needs from libSkeuSECompat, without the A9-only rest:
 * - MSHookFunction for (almost) any function, and several tweaks may hook the same one. The 6S version only took a few kinds of function start and
 *   gave the tweak a NULL "original" for the rest, which crashes a tweak that calls it.
 * - MSHookMessageEx without Substrate's remapped code pages.
 * - MSFindSymbol: Substrate maps the shared cache's symbol list at a file offset that is a multiple of 4K but not of 16K; this kernel maps those shifted.
 * - after a crash, or when an app hangs at launch: a report in skeuse_tweaks.log, and the tweak that did it is left out of that app until the next boot. */
#include <dlfcn.h>
#include <fcntl.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <mach-o/nlist.h>
#include <mach/mach.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "copylen.h"
#define TDIR "/Library/MobileSubstrate/DynamicLibraries/"
extern void sys_icache_invalidate(void *, unsigned long);

int skeuse_enh_disabled(const char *key, const char *off) { (void)key; return off && access(off, F_OK) == 0; }
int skeuse_log_open(void) {                                  /* the first place survives a reboot, sandboxed apps can only use the second */
    struct stat st; int fd = open("/private/var/mobile/Library/Logs/skeuse_tweaks.log", O_WRONLY | O_CREAT | O_APPEND, 0666);
    if (fd < 0) return open("/private/var/tmp/skeuse_tweaks.log", O_WRONLY | O_CREAT | O_APPEND, 0666);
    if (!fstat(fd, &st) && st.st_size > 1 << 20) ftruncate(fd, 0);
    return fd;
}
static void add(int fd, const char *s) { if (fd >= 0) { write(fd, s, strlen(s)); write(fd, "\n", 1); close(fd); } }
#define SAY(...) do { char t_[400]; snprintf(t_, sizeof t_, __VA_ARGS__); add(skeuse_log_open(), t_); } while (0)

/* Anonymous memory cannot hold code on this kernel; our own code pages can be opened for writing and closed again.
 * The kernel takes "execute" away from a page while it is writable, in units of 16K. So the pool has a 16K page of its own (build.sh checks it), and
 * poke() talks to the kernel itself: the system's vm_protect may be in the very page a tweak hooks. */
__asm__(".section __TEXT,__skeuse_tr,regular,pure_instructions\n.p2align 14\n.globl _skeuse_tramp_pool\n_skeuse_tramp_pool:\n.space 16384\n.text\n");
extern unsigned char skeuse_tramp_pool[16384];
static int protect(unsigned long at, unsigned long len, int prot) {      /* mach_vm_protect trap: port, address (64 bits), size (64 bits), set_max, protection */
    register unsigned r0 __asm__("r0") = mach_task_self_, r1 __asm__("r1") = at, r2 __asm__("r2") = 0, r3 __asm__("r3") = len, r4 __asm__("r4") = 0, r5 __asm__("r5") = 0, r6 __asm__("r6") = prot, ip __asm__("r12") = -14;
    __asm__ volatile("svc #0x80" : "+r"(r0), "+r"(r1), "+r"(r2), "+r"(r3), "+r"(ip) : "r"(r4), "r"(r5), "r"(r6) : "memory", "cc", "lr");
    return r0;
}
/* shortcut: another thread running code in the same 16K at this moment crashes, stop the other threads first if a tweak ever hooks late */
static int poke(unsigned char *to, const unsigned char *from, int n) {
    unsigned long pg = (unsigned long)to & ~0x3fffUL, len = (((unsigned long)to + n + 0x3fff) & ~0x3fffUL) - pg;
    int r = protect(pg, len, 0x3 | 0x10), r2;
    if (r) { SAY("ms-hook protect(%p) failed %d", to, r); return 0; }
    for (int i = 0; i < n; i++) ((volatile unsigned char *)to)[i] = from[i];
    r2 = protect(pg, len, 0x5); sys_icache_invalidate(to, n);
    if (r2) SAY("ms-hook protect back(%p) failed %d", to, r2);
    return 1;
}
static void ms_hook_function(void *target, void *repl, void **old) {
    unsigned a = (unsigned)target; int thumb = a & 1; unsigned char *f = (unsigned char *)(a & ~1u), b[32];
    static unsigned used;
    if (old) *old = target;                                  /* not hooked: the "original" is the function itself */
    if (!target || !repl) { SAY("ms-hook nothing to hook (target %p, replacement %p)", target, repl); return; }
    unsigned prev = ms_jump_target(f, a & ~1u, thumb);
    if (prev) { if (old) *old = (void *)prev; }              /* a second tweak: its original is the first one's replacement */
    else {
        int n = ms_copylen(f, thumb, thumb && a & 2 ? 10 : 8);
        if (!n || used + 32 > sizeof skeuse_tramp_pool) { SAY("ms-hook %p not hooked (%s): %02x%02x%02x%02x %02x%02x%02x%02x", target, n ? "no room" : "start cannot be moved", f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7]); return; }
        unsigned char *tr = skeuse_tramp_pool + used;
        memcpy(b, f, n); int m = n + ms_jump(b + n, (unsigned)tr + n, thumb, a + n);
        if (!poke(tr, b, m)) return;
        used += 32; if (old) *old = (void *)((unsigned)tr | thumb);
    }
    if (!poke(f, b, ms_jump(b, a & ~1u, thumb, (unsigned)repl)) && old) *old = target;
    else SAY("ms-hook %p -> %p%s", target, repl, prev ? " (chained)" : "");
}
static void ms_hook_message(void *cls, void *sel, void *imp, void **old) {
#define O(r, n, ...) r (*n)(__VA_ARGS__) = (r (*)(__VA_ARGS__))dlsym(RTLD_DEFAULT, #n)
    O(void *, class_getInstanceMethod, void *, void *); O(void *, method_getImplementation, void *); O(const char *, method_getTypeEncoding, void *);
    O(signed char, class_addMethod, void *, void *, void *, const char *); O(void *, method_setImplementation, void *, void *); O(const char *, sel_getName, void *);
    void *m = cls && sel && imp ? class_getInstanceMethod(cls, sel) : NULL;
    if (!m) { SAY("ms-hook no method %s in class %p", sel ? sel_getName(sel) : "?", cls); return; }
    if (old) *old = method_getImplementation(m);             /* shortcut: for an inherited method this is today's superclass code, look it up per call if a tweak hooks the superclass later */
    if (!class_addMethod(cls, sel, imp, method_getTypeEncoding(m))) method_setImplementation(m, imp);
}
static void *ms_mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off) {
    unsigned d = fd >= 0 && !(flags & MAP_FIXED) ? off & 0x3fff : 0;
    char *p = mmap(addr, len + d, prot, flags, fd, off - d);
    return p == MAP_FAILED ? p : p + d;
}
/* points one imported function of a loaded library at ours */
static int rebind(const struct mach_header *mh, long slide, const char *name, void *to) {
    const struct load_command *lc = (const void *)(mh + 1); const struct symtab_command *st = 0; const struct dysymtab_command *dy = 0; unsigned long le = 0; int hits = 0;
    for (unsigned i = 0; i < mh->ncmds; i++, lc = (const void *)((const char *)lc + lc->cmdsize)) {
        const struct segment_command *sg = (const void *)lc;
        if (lc->cmd == LC_SYMTAB) st = (const void *)lc;
        if (lc->cmd == LC_DYSYMTAB) dy = (const void *)lc;
        if (lc->cmd == LC_SEGMENT && !strcmp(sg->segname, "__LINKEDIT")) le = sg->vmaddr + slide - sg->fileoff;
    }
    if (!st || !dy || !le) return 0;
    const struct nlist *sy = (const void *)(le + st->symoff); const char *str = (const char *)(le + st->stroff); const unsigned *ind = (const unsigned *)(le + dy->indirectsymoff);
    lc = (const void *)(mh + 1);
    for (unsigned i = 0; i < mh->ncmds; i++, lc = (const void *)((const char *)lc + lc->cmdsize)) {
        const struct segment_command *sg = (const void *)lc; const struct section *se = (const void *)(sg + 1);
        for (unsigned k = 0; lc->cmd == LC_SEGMENT && k < sg->nsects; k++) {
            unsigned ty = se[k].flags & SECTION_TYPE; void **slot = (void **)(se[k].addr + slide);
            if (ty != S_LAZY_SYMBOL_POINTERS && ty != S_NON_LAZY_SYMBOL_POINTERS) continue;
            for (unsigned j = 0; j < se[k].size / 4; j++) {
                unsigned x = ind[se[k].reserved1 + j];
                if (!(x & (INDIRECT_SYMBOL_LOCAL | INDIRECT_SYMBOL_ABS)) && x < st->nsyms && !strcmp(str + sy[x].n_un.n_strx, name)) { slot[j] = to; hits++; }
            }
        }
    }
    return hits;
}

/* ---- crashes ---- */
const char *skeuse_loading;                                  /* the tweak being loaded right now */
static time_t g_start;
static const char *bad_file(void) { static char p[200]; if (!p[0]) snprintf(p, sizeof p, "/private/var/tmp/skeuse_tweaks_bad.%s", getprogname()); return p; }
int skeuse_tweak_bad(const char *name) {                     /* one name per line */
    char b[1024]; int fd = open(bad_file(), O_RDONLY); if (fd < 0) return 0;
    long n = read(fd, b, sizeof b - 1); close(fd); b[n > 0 ? n : 0] = 0;
    for (char *s, *p = b; (s = strsep(&p, "\n")); ) if (!strcmp(s, name)) return 1;
    return 0;
}
/* The file that holds this code address. Not dladdr: it waits for dyld's lock, which a thread stuck in a tweak's start code keeps for ever. */
static const char *where(unsigned pc, unsigned *base) {
    const char *best = "?"; *base = 0;
    for (unsigned i = 0; i < _dyld_image_count(); i++) { unsigned h = (unsigned)_dyld_get_image_header(i); if (h <= pc && h > *base) { *base = h; best = _dyld_get_image_name(i); } }
    return best ? best : "?";
}
static int frames(const unsigned *r, unsigned *pc, int max) {     /* r = r0-r12, sp, lr, pc */
    unsigned fp = r[7], f[2]; vm_size_t got; int n = 0; pc[n++] = r[15]; pc[n++] = r[14];
    while (n < max && !(fp & 3) && !vm_read_overwrite(mach_task_self(), fp, 8, (vm_address_t)f, &got) && f[1]) { pc[n++] = f[1]; if (f[0] <= fp) break; fp = f[0]; }
    return n;
}
static void report(const unsigned *pc, int n, char *bad, size_t size) {   /* bad: the first tweak found on this stack */
    for (int i = 0; i < n; i++) {
        unsigned base; const char *im = where(pc[i], &base), *s = strrchr(im, '/');
        SAY("  %d %08x %s+0x%x", i, pc[i], s ? s + 1 : im, pc[i] - base);
        if (!bad[0] && (s = strstr(im, TDIR))) { strlcpy(bad, s + strlen(TDIR), size); if (strrchr(bad, '.')) *strrchr(bad, '.') = 0; }
    }
}
static void leave_out(const char *bad) {
    if (!strcmp(bad, "DoubleSix")) return;            /* ours: apps do not fit the screen without it */
    add(open(bad_file(), O_WRONLY | O_CREAT | O_APPEND, 0666), bad); SAY("  %s stays out of %s until the next boot", bad, getprogname());
}
static void crashed(int sig, siginfo_t *si, void *ctx) {     /* returning runs into the same fault again, which then ends the app */
    const unsigned *r = (const unsigned *)&((ucontext_t *)ctx)->uc_mcontext->__ss;      /* r0-r12, sp, lr, pc, cpsr */
    char bad[128] = ""; unsigned pc[40], m[64]; vm_size_t got;
    signal(sig, SIG_DFL);                                    /* the second time it ends the app */
    signal(SIGALRM, SIG_DFL); alarm(5);                      /* a report that gets stuck must not turn the crash into a hang */
    SAY("CRASH %s[%d] signal %d address %p, %lds after loading tweaks%s%s", getprogname(), (int)getpid(), sig, si->si_addr, (long)(time(NULL) - g_start), skeuse_loading ? ", while loading " : "", skeuse_loading ? skeuse_loading : "");
    SAY("  r0 %08x r1 %08x r2 %08x r3 %08x r4 %08x r5 %08x r6 %08x r7 %08x sp %08x", r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[13]);
    report(pc, frames(r, pc, 40), bad, sizeof bad);
    if (!vm_read_overwrite(mach_task_self(), r[4] & ~3u, sizeof m, (vm_address_t)m, &got))      /* diagnosis: Driver.app dies with the driver's texture record in r4 */
        for (int i = 0; i < 64; i += 8) SAY("  r4+%02x: %08x %08x %08x %08x %08x %08x %08x %08x", i * 4, m[i], m[i+1], m[i+2], m[i+3], m[i+4], m[i+5], m[i+6], m[i+7]);
    if (!bad[0] && skeuse_loading) strlcpy(bad, skeuse_loading, sizeof bad);
    if (bad[0] && time(NULL) - g_start < 20) leave_out(bad);
}

/* ---- hangs ---- iOS ends an app whose main thread has not come up after 20 s and says nothing about why */
extern struct dispatch_queue_s _dispatch_main_q; extern void dispatch_async_f(struct dispatch_queue_s *, void *, void (*)(void *));
static volatile int g_alive; static thread_t g_main;
static void set_alive(void *x) { (void)x; g_alive = 1; }
static void *watch(void *x) {
    char bad[2][128] = { "", "" };
    for (int round = -1; round < 2; round++) {               /* asks the main thread to answer at 0, 5 and 10 s; no answer at 10 and 15 s is a hang */
        g_alive = 0; dispatch_async_f(&_dispatch_main_q, NULL, set_alive); sleep(5);
        if (round < 0 || g_alive) continue;
        SAY("HANG %s[%d] %lds after loading tweaks%s%s", getprogname(), (int)getpid(), (long)(time(NULL) - g_start), skeuse_loading ? ", while loading " : "", skeuse_loading ? skeuse_loading : "");
        thread_act_array_t th; mach_msg_type_number_t n = 0; if (task_threads(mach_task_self(), &th, &n)) return x;
        for (unsigned i = 0; i < n; i++) {
            unsigned r[17], pc[40]; mach_msg_type_number_t c = 17; int k = 0; char other[128] = "";
            if (th[i] == pthread_mach_thread_np(pthread_self()) || thread_suspend(th[i])) continue;
            if (!thread_get_state(th[i], 1 /* ARM_THREAD_STATE */, (thread_state_t)r, &c)) k = frames(r, pc, 40);
            thread_resume(th[i]);                            /* before the log: the thread may hold a lock it needs */
            SAY(" thread %u%s", i, th[i] == g_main ? " (main)" : ""); report(pc, k, th[i] == g_main ? bad[round] : other, sizeof other);
        }
    }
    if (bad[0][0] && !strcmp(bad[0], bad[1])) leave_out(bad[0]);
    return x;
}
/* This kernel says "arm64" when installd asks for the CPU, and installd then refuses every 32-bit app ("Incorrect architecture"). */
static kern_return_t my_host_info(host_t h, host_flavor_t fl, host_info_t info, mach_msg_type_number_t *cnt) {
    kern_return_t r = host_info(h, fl, info, cnt); host_basic_info_t b = (host_basic_info_t)info;
    if (!r && fl == HOST_BASIC_INFO && *cnt >= 5) { b->cpu_type = 12; b->cpu_subtype = 11; }      /* armv7s */
    return r;
}
__attribute__((constructor)) static void installd_cpu(void) {
    if (!strcmp(getprogname(), "installd")) SAY("installd[%d] CPU type fix: %d", (int)getpid(), rebind(_dyld_get_image_header(0), _dyld_get_image_vmaddr_slide(0), "_host_info", (void *)my_host_info));
}
void skeuse_ms_patch_msh(void) {   /* called by skeuse_tweaks.c once Substrate is loaded, before the tweaks */
    g_start = time(NULL);
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = crashed; sa.sa_flags = SA_SIGINFO;      /* not SA_RESETHAND: with it this system passes no crash context, and crashed() faulted for ever instead of ending the app */
    static const int sigs[] = { SIGSEGV, SIGBUS, SIGILL, SIGTRAP, SIGABRT, SIGFPE };
    for (unsigned i = 0; i < sizeof sigs / sizeof *sigs; i++) sigaction(sigs[i], &sa, NULL);
    pthread_t th;
    if (strstr(_dyld_get_image_name(0), "/Applications/")) {
        g_main = pthread_mach_thread_np(pthread_self());
        if (!pthread_create(&th, NULL, watch, NULL)) pthread_detach(th);
    }
    static const struct { const char *n; void *f; } fn[] = { { "MSHookFunction", (void *)ms_hook_function }, { "MSHookMessageEx", (void *)ms_hook_message } };
    for (int i = 0; i < 2; i++) {
        unsigned a = (unsigned)dlsym(RTLD_DEFAULT, fn[i].n); unsigned char b[10];
        if (!a || !poke((unsigned char *)(a & ~1u), b, ms_jump(b, a & ~1u, a & 1, (unsigned)fn[i].f))) SAY("ms-patch %s not replaced", fn[i].n);
    }
    Dl_info d; int hits = 0;
    if (dladdr(dlsym(RTLD_DEFAULT, "MSFindSymbol"), &d))
        for (unsigned i = 0; i < _dyld_image_count(); i++)
            if (_dyld_get_image_header(i) == d.dli_fbase) hits = rebind(d.dli_fbase, _dyld_get_image_vmaddr_slide(i), "_mmap", (void *)ms_mmap);
    if (!hits) SAY("ms-patch MSFindSymbol not fixed");
}
