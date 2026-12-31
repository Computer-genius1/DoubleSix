/* skeuse_sbstack_n61.c -- SpringBoard, backboardd and mediaserverd: what is the main thread waiting on after launch?
 * Every 0.5 s (2 s after the first minute, stops at 3 min) copy the main thread's frame chain and log it when it changes,
 * or a repeat count when it does not. The first time a stack is stuck for 2 s, log every other thread once as well.
 * In mediaserverd it also reports a crash. It logs to stderr there, because opening a log file fails in that process.
 * Observes only. While a thread is suspended nothing is called that could take a lock (it may hold malloc's or dyld's).
 */
#include <stdint.h>
#include <string.h>
#include <fcntl.h>

extern void *dlsym(void *, const char *);
extern int snprintf(char *, unsigned long, const char *, ...);
extern long write(int, const void *, unsigned long);
extern int open(const char *, int, ...);
#define RTLD_DEFAULT ((void *)-2)
#define LOG_DIR "/var/mobile/Library/Logs/"
#define DEPTH 48

typedef struct { const char *fname; void *fbase; const char *sname; void *saddr; } dlinfo;
static int (*x_suspend)(unsigned), (*x_resume)(unsigned), (*x_state)(unsigned, int, uint32_t *, unsigned *);
static int (*x_threads)(unsigned, unsigned **, unsigned *), (*x_dladdr)(const void *, dlinfo *), (*x_usleep)(unsigned), (*x_fsync)(int);
static unsigned (*x_self)(void);
static int (*x_vmread)(unsigned, uint32_t, uint32_t, uint32_t, uint32_t *);
static long (*x_time)(long *);
static uint64_t (*x_now)(void);
static unsigned (*x_alarm)(unsigned);
static void (*x_exit)(int);
static unsigned *x_task, g_main;
static uint64_t g_t0;
static int g_fd = -1;

#define LOG(fmt, ...) do { char b_[256]; int n_ = snprintf(b_, sizeof b_, fmt "\n", ##__VA_ARGS__); \
    if (n_ > 0) write(g_fd, b_, (unsigned long)(n_ < (int)sizeof b_ ? n_ : (int)sizeof b_ - 1)); } while (0)
static unsigned ms(void) { return (uint32_t)((x_now() - g_t0) >> 3) / 3000; }   /* 24 MHz timebase; 32-bit divide avoids importing __udivdi3 */

/* return addresses along the r7 chain; vm_read_overwrite so a bad frame pointer cannot crash us */
static int walk(uint32_t fp, uint32_t *f, int n) {
    uint32_t fr[2], got;
    for (; n < DEPTH && fp && !(fp & 3); fp = fr[0]) {
        if (x_vmread(*x_task, fp, 8, (uint32_t)(uintptr_t)fr, &got) || !fr[1]) break;
        f[n++] = fr[1];
        if (fr[0] <= fp) break;
    }
    return n;
}

static int grab(unsigned th, uint32_t *f) {
    uint32_t s[17]; unsigned cnt = 17; int n = 0;
    if (x_suspend(th)) return 0;
    if (!x_state(th, 1 /* ARM_THREAD_STATE */, s, &cnt)) {
        f[n++] = s[15]; f[n++] = s[14];
        n = walk(s[7], f, n);
    }
    x_resume(th);
    return n;
}

static void show(const uint32_t *f, int n) {
    for (int i = 0; i < n; i++) {
        dlinfo d; memset(&d, 0, sizeof d);
        const char *im = "?";
        if (x_dladdr((void *)(uintptr_t)f[i], &d) && d.fname) { im = strrchr(d.fname, '/'); im = im ? im + 1 : d.fname; }
        LOG("  %08x %s`%s+0x%x", f[i], im, d.sname ? d.sname : "?", d.saddr ? f[i] - (uint32_t)(uintptr_t)d.saddr : 0);
    }
}

static void dump(const char *what, uint32_t a, int lines) {
    uint32_t w[8], got;
    for (; lines--; a += 32) {
        if (x_vmread(*x_task, a, 32, (uint32_t)(uintptr_t)w, &got)) { LOG(" %s %08x unreadable", what, a); return; }
        LOG(" %s %08x: %08x %08x %08x %08x %08x %08x %08x %08x", what, a, w[0], w[1], w[2], w[3], w[4], w[5], w[6], w[7]);
    }
}

/* The old probe died reading the ucontext pointer, so nothing here trusts it: raw memory first (the saved registers are in
 * the signal frame above us), names second, with alarm() to end the process if dladdr blocks on a lock. */
static void crashed(int sig, void *info, void *uc) {
    uint32_t f[DEPTH], fp = (uint32_t)(uintptr_t)__builtin_frame_address(0);
    x_alarm(3);
    LOG("=== CRASH signal %d at %u ms info %p uc %p frame %08x", sig, ms(), info, uc, fp);
    dump("info", (uint32_t)(uintptr_t)info, 2);
    dump("uc", (uint32_t)(uintptr_t)uc, 3);
    dump("stk", fp & ~31u, 48);
    show(f, walk(fp, f, 0));
    LOG("=== CRASH end");
    x_exit(139);
}

/* all other threads; the camera plug-in (camera/build.sh) also asks for this */
__attribute__((visibility("default"))) void skeuse_dump_threads(const char *why) {
    unsigned *th = 0, c = 0, me = x_self();
    LOG("== %u ms epoch %ld %s, other threads:", ms(), x_time(0), why);
    if (!x_threads(*x_task, &th, &c))
        for (unsigned i = 0; i < c; i++)
            if (th[i] != me) { uint32_t o[DEPTH]; int m = grab(th[i], o); LOG(" T%u%s", i, th[i] == g_main ? " MAIN" : ""); show(o, m); }
    x_fsync(g_fd);
}

static void *sampler(void *arg) {
    static uint32_t prev[DEPTH], cur[DEPTH];
    int pn = 0, same = 0;
    (void)arg;
    while (ms() < 180000) {
        int n = grab(g_main, cur);
        if (n == pn && !memcmp(cur, prev, (unsigned long)n * 4)) {
            if (++same == 4) skeuse_dump_threads("STUCK 2 s");
        } else {
            if (same) LOG("== same stack x%d until %u ms", same, ms());
            LOG("== %u ms epoch %ld MAIN", ms(), x_time(0));
            show(cur, n);
            x_fsync(g_fd);
            memcpy(prev, cur, sizeof cur); pn = n; same = 0;
        }
        x_usleep(ms() < 60000 ? 500000 : 2000000);
    }
    LOG("== done, last stack repeated x%d", same);
    x_fsync(g_fd);
    return 0;
}

__attribute__((constructor))
static void init(void) {
    const char *(*progname)(void) = (const char *(*)(void))dlsym(RTLD_DEFAULT, "getprogname");
    if (!progname) return;
    int msd = !strcmp(progname(), "mediaserverd");
    int bbd = !strcmp(progname(), "backboardd");
    if (!msd && !bbd && strcmp(progname(), "SpringBoard")) return;
    int (*spawn)(void *, const void *, void *(*)(void *), void *) = dlsym(RTLD_DEFAULT, "pthread_create");
    x_suspend = dlsym(RTLD_DEFAULT, "thread_suspend");   x_resume = dlsym(RTLD_DEFAULT, "thread_resume");
    x_state   = dlsym(RTLD_DEFAULT, "thread_get_state"); x_threads = dlsym(RTLD_DEFAULT, "task_threads");
    x_dladdr  = dlsym(RTLD_DEFAULT, "dladdr");           x_usleep = dlsym(RTLD_DEFAULT, "usleep");
    x_fsync   = dlsym(RTLD_DEFAULT, "fsync");            x_self   = dlsym(RTLD_DEFAULT, "mach_thread_self");
    x_vmread  = dlsym(RTLD_DEFAULT, "vm_read_overwrite"); x_time  = dlsym(RTLD_DEFAULT, "time");
    x_now     = dlsym(RTLD_DEFAULT, "mach_absolute_time"); x_task = dlsym(RTLD_DEFAULT, "mach_task_self_");
    if (!spawn || !x_suspend || !x_resume || !x_state || !x_threads || !x_dladdr || !x_usleep || !x_fsync || !x_self ||
        !x_vmread || !x_time || !x_now || !x_task) return;
    g_fd = msd ? 2 : open(bbd ? LOG_DIR "skeuse_bbstack.log" : LOG_DIR "skeuse_sbstack.log", O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (g_fd < 0) return;
    g_t0 = x_now(); g_main = x_self();
    LOG("=== sbstack loaded epoch %ld", x_time(0));
    if (msd) {
        static const int sigs[] = { 3, 4, 5, 6, 8, 10, 11, 12 };
        struct { void *fn; uint32_t mask; int flags; } sa = { crashed, 0, 0x44 /* SA_SIGINFO | SA_RESETHAND */ };
        int (*act)(int, const void *, void *) = dlsym(RTLD_DEFAULT, "sigaction");
        x_alarm = dlsym(RTLD_DEFAULT, "alarm"); x_exit = dlsym(RTLD_DEFAULT, "_exit");
        if (act && x_alarm && x_exit) for (unsigned i = 0; i < sizeof sigs / sizeof *sigs; i++) act(sigs[i], &sa, 0);
    }
    void *t; spawn(&t, 0, sampler, 0);
}
