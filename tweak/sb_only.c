/* Things only SpringBoard needs. skeuse_sbfix.c is built with getprogname=doublesix_sb_only: only its SpringBoard part (deleting an app hangs) runs here.
 * The rest needs the 6S's Secure Enclave and sign-in files, which this port does not have. */
#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <glob.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
extern const char *getprogname(void);
const char *doublesix_sb_only(void) { const char *n = getprogname(); return n && !strcmp(n, "SpringBoard") ? n : ""; }
int skeuse_sep_lock_state(void) { return -1; }

/* A new wallpaper only appeared after a respring: do what SpringBoard does on com.apple.springboard.wallpaperchanged when the picture files change.
 * shortcut: looks once a second, use the notification itself once it is known why it does not arrive (the log says whether it does). */
static void say(const char *s) { int f = open("/private/var/tmp/doublesix_wallpaper.log", O_WRONLY | O_CREAT | O_APPEND, 0666); if (f >= 0) { write(f, s, strlen(s)); close(f); } }
static void check(CFRunLoopTimerRef t, void *info) {
    static long long shown = -1, last; long long now = 0; struct stat s;
    static const char *const f[] = { "/var/mobile/Library/SpringBoard/LockBackground.cpbitmap", "/var/mobile/Library/SpringBoard/HomeBackground.cpbitmap" };
    for (int i = 0; i < 2; i++) if (!stat(f[i], &s)) now = now * 31 + s.st_mtimespec.tv_sec * 1000003LL + s.st_mtimespec.tv_nsec + s.st_size + (long long)s.st_ino;
    if (shown == -1) shown = last = now;
    int settled = now == last; last = now;                  /* unchanged for a second: the file is complete */
    if (!settled || now == shown) return;
    shown = now;
    void *(*cls)(const char *) = (void *(*)(const char *))dlsym(RTLD_DEFAULT, "objc_getClass"), *(*sel)(const char *) = (void *(*)(const char *))dlsym(RTLD_DEFAULT, "sel_registerName");
    void (*msg)(void *, void *) = (void (*)(void *, void *))dlsym(RTLD_DEFAULT, "objc_msgSend"); void *c = cls && sel && msg ? cls("SBWallpaperImage") : 0;
    if (!c) return;
    msg(c, sel("clearCachedWallpaper"));
    CFNotificationCenterPostNotification(CFNotificationCenterGetLocalCenter(), CFSTR("SBWallpaperDidChangeNotification"), 0, 0, 1);
    say("picture file changed: wallpaper reloaded\n");
}
static void arrived(CFNotificationCenterRef c, void *o, CFStringRef n, const void *obj, CFDictionaryRef i) { say("wallpaperchanged notification arrived\n"); }
/* SpringBoard makes these icon files at every start (24 MB) and never deletes them; only a restart of the phone does. This runs before it makes new ones. */
static void old_files(void) {
    glob_t g; if (glob("/tmp/{ghostlyIcons,gridImages,iconImages,iconLabels_gray,iconLabels_color}.??????", GLOB_BRACE | GLOB_NOSORT, 0, &g)) return;
    for (size_t i = 0; i < g.gl_pathc; i++) unlink(g.gl_pathv[i]);
    globfree(&g);
}
__attribute__((constructor)) static void init(void) {
    if (!*doublesix_sb_only()) return;
    old_files();
    CFRunLoopAddTimer(CFRunLoopGetMain(), CFRunLoopTimerCreate(0, CFAbsoluteTimeGetCurrent() + 5, 1, 0, 0, check, 0), kCFRunLoopCommonModes);
    CFNotificationCenterAddObserver(CFNotificationCenterGetDarwinNotifyCenter(), "doublesix", arrived, CFSTR("com.apple.springboard.wallpaperchanged"), 0, CFNotificationSuspensionBehaviorDeliverImmediately);
}
