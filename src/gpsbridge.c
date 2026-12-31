/* gpsbridge: lets iOS 6's locationd use the iPhone 6 modem's GPS. Loaded into locationd only (DYLD_INSERT_LIBRARIES).
   iOS 6 reaches the modem through libUSBControlDynamic, which looks for USB classes this iOS 10 kernel does not have and sends modem
   reset/power commands whose numbers mean something else here. This replaces the few functions locationd uses: messages go straight to the
   modem's USB interface, and nothing here can reset the modem, turn its radio on or write its memory. */
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <syslog.h>
#include <unistd.h>
#include <CoreFoundation/CoreFoundation.h>

extern CFMutableDictionaryRef IOServiceMatching(const char *);
extern int IOServiceGetMatchingServices(unsigned, CFDictionaryRef, unsigned *), IOObjectRelease(unsigned), IOServiceOpen(unsigned, unsigned, unsigned, unsigned *), IOServiceClose(unsigned);
extern unsigned IOIteratorNext(unsigned);
extern CFTypeRef IORegistryEntryCreateCFProperty(unsigned, CFStringRef, CFAllocatorRef, unsigned);
extern int IOConnectCallMethod(unsigned, uint32_t, const uint64_t *, uint32_t, const void *, size_t, uint64_t *, uint32_t *, void *, size_t *);
extern void *IONotificationPortCreate(unsigned); extern void IONotificationPortDestroy(void *); extern CFRunLoopSourceRef IONotificationPortGetRunLoopSource(void *);
extern int IOServiceAddMatchingNotification(void *, const char *, CFDictionaryRef, void (*)(void *, unsigned), void *, unsigned *);
extern unsigned mach_task_self_;

enum { PRODUCT = 0x9011, IFN = 9 /* free of the test tool, which uses 5 */, BIT = 1 << IFN, OPEN = 0, CLOSE = 1, READ_PIPE = 6, ABORT_PIPE = 9, REQ_OUT = 12, REQ_IN = 13 }; /* user-client command numbers, as in cell/sahara.c */
#define LOG(...) syslog(LOG_NOTICE, "gpsbridge: " __VA_ARGS__)

typedef struct Msg { struct Msg *next; int n, at; uint8_t d[]; } Msg;
static pthread_mutex_t L = PTHREAD_MUTEX_INITIALIZER, E = PTHREAD_MUTEX_INITIALIZER; /* L: queue and flags; E: open/close */
static pthread_cond_t C = PTHREAD_COND_INITIALIZER;
static Msg *head, **tail = &head; static int count, active, stop, unblock; static unsigned conn; static pthread_t reader;

static int num(unsigned o, CFStringRef k) { int v = -1; CFTypeRef n = IORegistryEntryCreateCFProperty(o, k, 0, 0); if (n) { if (CFGetTypeID(n) == CFNumberGetTypeID()) CFNumberGetValue(n, kCFNumberIntType, &v); CFRelease(n); } return v; }
static unsigned find_modem(void) { /* the caller releases it */
    unsigned it = 0, o, r = 0; IOServiceGetMatchingServices(0, IOServiceMatching("IOUSBHostInterface"), &it);
    while (it && (o = IOIteratorNext(it))) { if (!r && num(o, CFSTR("idVendor")) == 0x5c6 && num(o, CFSTR("idProduct")) == PRODUCT && num(o, CFSTR("bInterfaceNumber")) == IFN) r = o; else IOObjectRelease(o); }
    if (it) IOObjectRelease(it); return r; }
static int present(void) { unsigned o = find_modem(); if (o) IOObjectRelease(o); return o != 0; }
static void drop_all(void) { while (head) { Msg *m = head; head = m->next; free(m); } tail = &head; count = 0; }

static void *read_loop(void *x) { (void)x;
    static uint8_t b[4096]; int bad = 0;
    for (;;) {
        pthread_mutex_lock(&L); int s = stop; pthread_mutex_unlock(&L); if (s) return 0;
        uint64_t v = 0, rq[9] = { 0, 0xa1, 1, 0, IFN, sizeof b, (uintptr_t)b, 300, 300 }; uint32_t k = 1; size_t n = sizeof b; memset(b, 0, 3);
        if (IOConnectCallMethod(conn, REQ_IN, rq, 9, 0, 0, &v, &k, b, &n) == 0 && n > 12 && b[0] == 1) {
            size_t len = 1u + (b[1] | b[2] << 8); if (len > n) len = n; Msg *m = malloc(sizeof *m + len); bad = 0; if (!m) continue;
            m->next = 0; m->n = (int)len; m->at = 0; memcpy(m->d, b, len); pthread_mutex_lock(&L);
            if (count >= 256) { Msg *o = head; head = o->next; if (!head) tail = &head; free(o); count--; } /* nobody is reading: keep the newest */
            *tail = m; tail = &m->next; count++; pthread_cond_broadcast(&C); pthread_mutex_unlock(&L); continue; }
        uint8_t note[64]; size_t z = sizeof note; uint64_t p[5] = { 1, 0, 0, 0, 0 }; int e = IOConnectCallMethod(conn, READ_PIPE, p, 5, 0, 0, 0, 0, note, &z); /* sleeps until the modem has something */
        if (!e) { bad = 0; continue; }
        if (!present() || ++bad > 25) { pthread_mutex_lock(&L); s = stop; active = 0; pthread_cond_broadcast(&C); pthread_mutex_unlock(&L); if (!s) LOG("lost the modem (0x%x)", e); return 0; }
        usleep(200000);
    } }

/* the replacements for class USBQMIInterface */
static void *b_create(void *s) { (void)s; return calloc(1, 16); } /* locationd frees it */
static void *b_destroy(void *t) { return t; }
static void *b_controller(void *t, const char *name) { (void)t; (void)name; return &conn; }
static int b_interface(void *c) { (void)c; return IFN; }
static int b_teardown(void *t) { (void)t; pthread_mutex_lock(&E);
    if (conn) { uint64_t p = 1; pthread_mutex_lock(&L); stop = 1; active = 0; pthread_cond_broadcast(&C); pthread_mutex_unlock(&L);
        IOConnectCallMethod(conn, ABORT_PIPE, &p, 1, 0, 0, 0, 0, 0, 0); pthread_join(reader, 0); IOConnectCallMethod(conn, CLOSE, 0, 0, 0, 0, 0, 0, 0, 0); IOServiceClose(conn); conn = 0;
        pthread_mutex_lock(&L); drop_all(); pthread_mutex_unlock(&L); LOG("modem closed"); }
    pthread_mutex_unlock(&E); return 1; }
static int b_engage(void *t) { pthread_mutex_lock(&L); int on = active; pthread_mutex_unlock(&L); if (on) return 1;
    b_teardown(t); pthread_mutex_lock(&E); unsigned o = find_modem(); uint64_t one = 1; int e = -1;
    if (o) { e = IOServiceOpen(o, mach_task_self_, 0, &conn); IOObjectRelease(o); if (e) conn = 0; else if ((e = IOConnectCallMethod(conn, OPEN, &one, 1, 0, 0, 0, 0, 0, 0))) { IOServiceClose(conn); conn = 0; } }
    if (!e) { stop = 0; active = 1; if ((e = pthread_create(&reader, 0, read_loop, 0))) { active = 0; IOConnectCallMethod(conn, CLOSE, 0, 0, 0, 0, 0, 0, 0, 0); IOServiceClose(conn); conn = 0; } }
    if (e) LOG("cannot open the modem (%s, 0x%x)", o ? "busy" : "not loaded", e); else LOG("modem open");
    pthread_mutex_unlock(&E); return !e; }
static int b_recover(void *t) { (void)t; return 1; }
static void b_reason(void *str) { extern void mk(void *, const char *, const void *) __asm("__ZNSsC1EPKcRKSaIcE"); char a = 0; mk(str, "modem USB link lost", &a); }
/* device service: "set operating mode" (radio on) and "write memory item" stay blocked. msg = the 16-bit id after the 6-byte QMUX and 3-byte service header */
static int blocked(const uint8_t *d, int n) { unsigned m = n > 10 && d[4] == 2 ? d[9] | (unsigned)d[10] << 8 : 0; return m == 0x2e || m == 0x5556; }
static int b_write(int i, const uint8_t *d, int n) { (void)i; pthread_mutex_lock(&L); int on = active; pthread_mutex_unlock(&L); if (!on || n < 1 || n > 4096) return -1; if (blocked(d, n)) { LOG("blocked a command that would change the modem"); return n; }
    uint64_t w[9] = { 0, 0x21, 0, 0, IFN, (uint64_t)n, (uintptr_t)d, 1000, 1000 }; int e = IOConnectCallMethod(conn, REQ_OUT, w, 9, d, (size_t)n, 0, 0, 0, 0); if (e) LOG("write failed (0x%x)", e); return e ? -1 : 0; }
static int b_read(int i, uint8_t *d, int n) { (void)i; pthread_mutex_lock(&L); int r = active ? 0 : -1; Msg *m = head;
    if (m && n > 0) { r = m->n - m->at < n ? m->n - m->at : n; memcpy(d, m->d + m->at, (size_t)r); if ((m->at += r) == m->n) { head = m->next; if (!head) tail = &head; count--; free(m); } }
    pthread_mutex_unlock(&L); return r; }
static int b_select(int *rd, int *ex) { if (!rd || !(*rd & BIT)) return 0;
    pthread_mutex_lock(&L); while (!unblock && !head && active) pthread_cond_wait(&C, &L);
    int u = unblock, h = head != 0; unblock = 0; pthread_mutex_unlock(&L);
    *rd = !u && h ? BIT : 0; int lost = !u && !h; if (ex) *ex = lost ? BIT : 0; if (lost) usleep(100000); /* the caller may ask again at once */
    return !u; }
static void b_unblock(int set) { if (set & BIT) { pthread_mutex_lock(&L); unblock = 1; pthread_cond_broadcast(&C); pthread_mutex_unlock(&L); } }

/* the replacements for TelephonyBaseband*: "in reset" means "the modem is not on the USB port". The controller is a CFArray whose release ends the notifications. */
typedef void (*ResetCB)(void *, unsigned, unsigned, void *);
typedef struct Watch { void *port; ResetCB cb; void *ctx; unsigned it[2]; int up; CFRunLoopTimerRef again; struct Watch *next; } Watch;
static Watch *watches; /* under L */
static void changed(void *w_, unsigned it) { Watch *w = w_; unsigned o; while ((o = IOIteratorNext(it))) IOObjectRelease(o); int up = present(); if (up == w->up) return; w->up = up; LOG("modem %s", up ? "appeared" : "went away"); w->cb(w->ctx, 0, up ? 0xe3ff8001 : 0xe3ff8000, 0); }
/* After an error locationd asks for a modem reset and opens the link again only once the modem has gone and come back. The modem is not reset here: locationd is told both. */
static void again(CFRunLoopTimerRef t, void *w_) { (void)t; Watch *w = w_; if (!w->up) return; w->up = 0; w->cb(w->ctx, 0, 0xe3ff8000, 0); changed(w, 0); }
typedef struct { int domain, error; } CTError;
extern CTError _CTServerConnectionResetModemWithCrashLogs(void *, CFStringRef, int);
static CTError ct_reset(void *c, CFStringRef why, int logs) { (void)c; (void)why; (void)logs; LOG("reset asked for: opening the link again"); pthread_mutex_lock(&L);
    for (Watch *w = watches; w; w = w->next) CFRunLoopTimerSetNextFireDate(w->again, CFAbsoluteTimeGetCurrent() + 3); /* 3 s: an error that stays must not make a busy loop */
    pthread_mutex_unlock(&L); return (CTError){ 0, 0 }; }
static void unwatch(Watch *w) { pthread_mutex_lock(&L); for (Watch **p = &watches; *p; p = &(*p)->next) if (*p == w) { *p = w->next; break; } pthread_mutex_unlock(&L);
    if (w->again) { CFRunLoopTimerInvalidate(w->again); CFRelease(w->again); } if (w->port) IONotificationPortDestroy(w->port); for (int i = 0; i < 2; i++) if (w->it[i]) IOObjectRelease(w->it[i]); memset(w, 0, sizeof *w); }
static void ctl_release(CFAllocatorRef a, const void *w) { (void)a; unwatch((Watch *)w); free((void *)w); }
static CFArrayRef t_create(CFAllocatorRef a) { Watch *w = calloc(1, sizeof *w); if (!w) return 0; const CFArrayCallBacks cb = { 0, 0, ctl_release, 0, 0 }; const void *v = w; CFArrayRef r = CFArrayCreate(a, &v, 1, &cb); if (!r) free(w); return r; }
static int t_getreset(CFArrayRef c, uint8_t *out) { if (!c || !out) return 0; *out = !present(); return 1; }
static int t_register(CFArrayRef c, CFRunLoopRef rl, ResetCB cb, void *ctx) { if (!c || !rl || !cb) return 0; Watch *w = (Watch *)CFArrayGetValueAtIndex(c, 0); unwatch(w);
    if (!(w->port = IONotificationPortCreate(0))) return 0; w->cb = cb; w->ctx = ctx; w->up = present(); static const char *k[] = { "IOServiceFirstMatch", "IOServiceTerminate" };
    CFRunLoopAddSource(rl, IONotificationPortGetRunLoopSource(w->port), kCFRunLoopCommonModes);
    for (int i = 0; i < 2; i++) { if (IOServiceAddMatchingNotification(w->port, k[i], IOServiceMatching("IOUSBHostInterface"), changed, w, &w->it[i])) { unwatch(w); return 0; } changed(w, w->it[i]); } /* reading the list once arms it */
    CFRunLoopTimerContext x = { 0, w, 0, 0, 0 }; if (!(w->again = CFRunLoopTimerCreate(0, CFAbsoluteTimeGetCurrent() + 5e8, 5e8, 0, 0, again, &x))) { unwatch(w); return 0; } /* sleeps for 16 years unless ct_reset wakes it */
    CFRunLoopAddTimer(rl, w->again, kCFRunLoopCommonModes); pthread_mutex_lock(&L); w->next = watches; watches = w; pthread_mutex_unlock(&L);
    return 1; }

#define SWAP(n, fn, sym) extern void o##n(void) __asm(sym); __attribute__((used, section("__DATA,__interpose"))) static const struct { const void *a, *b; } i##n = { (const void *)fn, (const void *)o##n };
#define USBQ "__ZN15USBQMIInterface"
SWAP(1, b_create, USBQ "6createEPNS_18USBInterfaceStructE") SWAP(2, b_destroy, USBQ "D1Ev") SWAP(3, b_controller, USBQ "19createUSBControllerEPKc") SWAP(4, b_interface, USBQ "12getInterfaceEPv")
SWAP(5, b_engage, USBQ "6engageEv") SWAP(6, b_teardown, USBQ "8tearDownEv") SWAP(7, b_recover, USBQ "7recoverEv") SWAP(8, b_reason, USBQ "19getFatalErrorReasonEv")
SWAP(9, b_write, USBQ "18writeUSBControllerEiPhi") SWAP(10, b_read, USBQ "17readUSBControllerEiPhi") SWAP(11, b_select, USBQ "19selectUSBControllerEPiS0_") SWAP(12, b_unblock, USBQ "26unblockSelectUSBControllerEi")
SWAP(13, t_create, "_TelephonyBasebandCreateController") SWAP(14, t_getreset, "_TelephonyBasebandGetReset") SWAP(15, t_register, "_TelephonyBasebandRegisterForReset")
SWAP(16, ct_reset, "__CTServerConnectionResetModemWithCrashLogs")
