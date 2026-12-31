/* n61 Cydia tweak: iOS 6 does not know the iPhone 6's 375x667 screen and would run apps at iPhone 4 size (320x480). Same method as the 6S
 * (Skeuse/tools/skeuse_fullscreen.c): apps use the whole screen. Calculator, Notes, Compass and Weather default to Enlarged (drawn at 568 pt, their artwork's height, then zoomed to fill); change any of them in Settings > DoubleSix.
 * An app with its own size (sizes.m; key "size-<bundle id>") uses that: 1 = iPhone 5, 2 = iPhone 5 enlarged to fill the screen, 3 = iPhone 6.
 * Loaded into every UIKit process by the filter; log: /private/var/tmp/doublesix_appsize.log */
#include <dirent.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>
#include <CoreFoundation/CoreFoundation.h>
typedef struct { float x, y, w, h; } ScreenRect;              /* returned through r0 on armv7s, like CGRect */
typedef ScreenRect (*RectIMP)(void *, void *); typedef ScreenRect (*FrameIMP)(void *, void *, int);
extern const char *_dyld_get_image_name(uint32_t);
typedef struct { float a, b, c, d, tx, ty; } Affine;
float doublesix_w = 375, doublesix_h = 667;                         /* also read by keyboard.c */
#define W doublesix_w
#define H doublesix_h
void doublesix_keyboard_init(void);
static RectIMP real_bounds; static FrameIMP real_frame; static void *sel_bounds;

static ScreenRect bounds(void *self, void *cmd) { (void)self; (void)cmd; ScreenRect r = { 0, 0, W, H }; return r; }
static void not_classic(void *self, void *cmd, int on) { (void)self; (void)cmd; (void)on; }
static ScreenRect frame(void *self, void *cmd, int orientation) {              /* keep whatever UIKit took off for the status bar, in any orientation */
    ScreenRect b = real_bounds(self, sel_bounds), r = real_frame(self, cmd, orientation); r.w += W - b.w; r.h += H - b.h; return r;
}
static float no_offset(void *self, void *cmd) { (void)self; (void)cmd; return 0; }
static int has_tall_art(const char *exe) {
    char dir[1024]; const char *e = strrchr(exe, '/'); if (!e || (size_t)(e - exe) >= sizeof dir) return 0;
    memcpy(dir, exe, e - exe); dir[e - exe] = 0;
    DIR *d = opendir(dir); struct dirent *n; int yes = 0; if (!d) return 0;
    while (!yes && (n = readdir(d))) yes = strstr(n->d_name, "-568h@2x") != 0;
    closedir(d); return yes;
}
static CFPropertyListRef prefs(void) {                  /* read the file itself: CFPreferences would look in the app's own container */
    static unsigned char b[65536]; int f = open("/var/mobile/Library/Preferences/com.doublesix.appsize.plist", O_RDONLY); if (f < 0) return 0;
    ssize_t n = read(f, b, sizeof b); close(f); if (n <= 0 || n == sizeof b) return 0;
    CFDataRef d = CFDataCreate(0, b, n); CFPropertyListRef p = d ? CFPropertyListCreateWithData(0, d, 0, 0, 0) : 0;
    if (d) CFRelease(d);
    if (p && CFGetTypeID(p) != CFDictionaryGetTypeID()) { CFRelease(p); p = 0; }
    return p;
}
int doublesix_app_size(CFStringRef bundle) {               /* 1, 2, 3, or 0 while nothing is chosen */
    CFPropertyListRef p = bundle ? prefs() : 0; int n = 0; if (!p) return 0;
    CFStringRef k = CFStringCreateWithFormat(0, 0, CFSTR("size-%@"), bundle); CFTypeRef v = k ? CFDictionaryGetValue(p, k) : 0;
    if (v && CFGetTypeID(v) == CFNumberGetTypeID()) CFNumberGetValue(v, kCFNumberIntType, &n);
    if (k) CFRelease(k);
    CFRelease(p); return n >= 1 && n <= 3 ? n : 0;
}
static int default_size(const char *exe) {             /* Enlarged for these four; still changeable in Settings */
    return strstr(exe, "/Calculator.app") || strstr(exe, "/MobileNotes.app") || strstr(exe, "/Compass.app") || strstr(exe, "/Weather.app") ? 2 : 0;
}
int doublesix_app_frame(CFStringRef bundle, const char *app, float *w, float *h) {   /* what an app covers of the screen, for layout.m; app = path of the .app */
    char exe[1100]; int size = doublesix_app_size(bundle); *w = 375; *h = 667; if (!app || snprintf(exe, sizeof exe, "%s/x", app) >= (int)sizeof exe) return size;
    if (!size) size = default_size(exe);
    if (size != 1 && size != 2) return size;
    int tall = has_tall_art(exe) || default_size(exe); *w = size == 2 ? 375 : 320; *h = tall ? (size == 2 ? 667 : 568) : 480 * *w / 320; return size;
}
/* Enlarged: an app smaller than the screen draws, and takes touches, through a layer that UIKit centres on the screen. Scale that layer. UIKit sets its transform afresh in each call. */
static void (*real_layer)(void *, void *); static void *(*send)(void *, void *); static void (*send_stret)(Affine *, void *, void *); static void *(*get_ivar)(void *, const char *, void **); static void *sel_get, *sel_set;
static void zoomed_layer(void *self, void *cmd) {
    real_layer(self, cmd); void *l = 0; get_ivar(self, "_transformLayer", &l); if (!l) return;
    Affine t; send_stret(&t, l, sel_get); float x = 375 / W, y = H == 568 ? 667 / H : x;
    t.a *= x; t.b *= x; t.c *= y; t.d *= y; ((void (*)(void *, void *, Affine))send)(l, sel_set, t);
}
__attribute__((constructor)) static void init(void) {
    const char *exe = _dyld_get_image_name(0);          /* only apps: SpringBoard and AssistiveTouch need the real 375x667 */
    if (!exe || !(strstr(exe, "/Applications/")) || !strstr(exe, ".app/")) { doublesix_keyboard_init(); return; }
    int size = doublesix_app_size(CFBundleGetIdentifier(CFBundleGetMainBundle()));
    int edef = default_size(exe); if (!size) size = edef;
    if (size == 1 || size == 2) { W = 320; H = (has_tall_art(exe) || edef) ? 568 : 480; }   /* 568 so their -568h art loads; Enlarged (2) then scales it to fill */
    doublesix_keyboard_init();
    void *(*cls)(const char *) = (void *(*)(const char *))dlsym(RTLD_DEFAULT, "objc_getClass"), *(*sel)(const char *) = (void *(*)(const char *))dlsym(RTLD_DEFAULT, "sel_registerName");
    void *(*meth)(void *, void *) = (void *(*)(void *, void *))dlsym(RTLD_DEFAULT, "class_getInstanceMethod"), *(*set)(void *, void *) = (void *(*)(void *, void *))dlsym(RTLD_DEFAULT, "method_setImplementation");
    if (!cls || !sel || !meth || !set) return;
    void *c = cls("UIScreen"), *mb = c ? meth(c, sel_bounds = sel("bounds")) : 0, *mf = c ? meth(c, sel("_applicationFrameForInterfaceOrientation:")) : 0;   /* applicationFrame asks this; so does UIKit when a full-screen page closes */
    if (!mb || !mf) return;
    real_bounds = (RectIMP)set(mb, (void *)bounds); real_frame = (FrameIMP)set(mf, (void *)frame);
    /* SpringBoard starts every app without Default-667h art as "classic" (an iPhone 4 app on a taller screen): UIKit then reports a 640x960 screen, so
     * Camera draws its iPhone 4 buttons. An app that gets the whole screen is not classic; a 568 pt one is, that centres it. */
    if (W == 375 && H == 667 && (c = cls("UIApplication")) && (mb = meth(c, sel("_setIsClassic:")))) set(mb, (void *)not_classic);
    if (size == 2 && W == 320 && (c = cls("UIWindow")) && (mb = meth(c, sel("_updateTransformLayer")))) {
        send = (void *(*)(void *, void *))dlsym(RTLD_DEFAULT, "objc_msgSend"); send_stret = (void (*)(Affine *, void *, void *))dlsym(RTLD_DEFAULT, "objc_msgSend_stret");
        get_ivar = (void *(*)(void *, const char *, void **))dlsym(RTLD_DEFAULT, "object_getInstanceVariable"); sel_get = sel("affineTransform"); sel_set = sel("setAffineTransform:");
        if (send && send_stret && get_ivar) real_layer = (void (*)(void *, void *))set(mb, (void *)zoomed_layer);
    }
    /* The keyboard's window covers the whole screen in a smaller app, at an offset UIKit only knows downwards: it stood 27 pt too far left. Treat it like the app's own windows. */
    void *mt, *mw;
    if (W == 320 && (c = cls("UIWindow")) && (mw = meth(c, sel("_updateTransformLayerForClassicPresentation"))) && (mb = meth(c, sel("_classicOffset"))) && (c = cls("UITextEffectsWindow")) && (mt = meth(c, sel("_updateTransformLayerForClassicPresentation"))) && mt != mw) {
        void *(*imp)(void *) = (void *(*)(void *))dlsym(RTLD_DEFAULT, "method_getImplementation"); if (imp) { set(mt, imp(mw)); set(mb, (void *)no_offset); }
    }
    int f = open("/private/var/tmp/doublesix_appsize.log", O_WRONLY | O_CREAT | O_APPEND, 0666); if (f < 0) return;
    char b[600]; int n = snprintf(b, sizeof b, "%s %dx%d%s\n", exe, (int)W, (int)H, real_layer ? " enlarged" : ""); write(f, b, n < (int)sizeof b ? n : (int)sizeof b - 1); close(f);
}
